"""Araçlar: dönüştürücüler, sütun düzenleyici, çalıştır, makro, kısayol eşleyici, stil yapılandırıcı."""
import base64
import binascii
import difflib
import hashlib
import html
import json
import os
import re
import shlex
import urllib.parse
import uuid
import xml.dom.minidom

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QKeySequence
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QFormLayout, QLabel, QLineEdit, QSpinBox,
    QRadioButton, QCheckBox, QComboBox, QPushButton, QDialogButtonBox, QTableWidget,
    QTableWidgetItem, QHeaderView, QKeySequenceEdit, QFontComboBox, QPlainTextEdit,
    QGroupBox, QApplication, QAbstractItemView, QTabWidget, QWidget, QListWidget,
)

from . import themes, languages


# ===================================================================== metin dönüşümleri
def b64_encode(s):
    return base64.b64encode(s.encode("utf-8")).decode("ascii")


def b64_decode(s):
    data = base64.b64decode(re.sub(r"\s+", "", s) + "=" * (-len(re.sub(r"\s+", "", s)) % 4))
    return data.decode("utf-8", errors="replace")


def url_encode(s):
    return urllib.parse.quote(s, safe="")


def url_decode(s):
    return urllib.parse.unquote(s)


def html_escape(s):
    return html.escape(s, quote=True)


def html_unescape(s):
    return html.unescape(s)


def to_hex(s):
    return " ".join(f"{b:02X}" for b in s.encode("utf-8"))


def from_hex(s):
    return binascii.unhexlify(re.sub(r"[^0-9A-Fa-f]", "", s)).decode("utf-8", errors="replace")


def json_pretty(s, indent=4):
    return json.dumps(json.loads(s), indent=indent, ensure_ascii=False)


def json_minify(s):
    return json.dumps(json.loads(s), separators=(",", ":"), ensure_ascii=False)


def json_sort(s):
    return json.dumps(json.loads(s), indent=4, ensure_ascii=False, sort_keys=True)


def xml_pretty(s):
    # "Billion laughs" / dış varlık saldırılarına karşı DTD varlık tanımlarını reddet
    if re.search(r"<!ENTITY", s, re.IGNORECASE) or re.search(r"<!DOCTYPE[^>]*\[", s, re.IGNORECASE):
        raise ValueError("Güvenlik: DTD/ENTITY tanımı içeren XML biçimlendirilmez.")
    pretty = xml.dom.minidom.parseString(s.encode("utf-8")).toprettyxml(indent="    ")
    return "\n".join(line for line in pretty.splitlines() if line.strip())


TRANSFORMS = {
    "Base64 Kodla": b64_encode, "Base64 Çöz": b64_decode,
    "URL Kodla": url_encode, "URL Çöz": url_decode,
    "HTML Kaçış Karakterleri": html_escape, "HTML Kaçışını Çöz": html_unescape,
    "ASCII → HEX": to_hex, "HEX → ASCII": from_hex,
}

HASHES = ["MD5", "SHA-1", "SHA-256", "SHA-512"]


def compute_hash(algo, text):
    h = {"MD5": hashlib.md5, "SHA-1": hashlib.sha1, "SHA-256": hashlib.sha256,
         "SHA-512": hashlib.sha512}[algo]
    return h(text.encode("utf-8")).hexdigest()


def new_uuid():
    return str(uuid.uuid4())


def make_diff(a_name, a_text, b_name, b_text):
    return "".join(difflib.unified_diff(
        a_text.splitlines(keepends=True), b_text.splitlines(keepends=True),
        fromfile=a_name, tofile=b_name, n=3))


# ===================================================================== Karşılaştırma
class CompareDialog(QDialog):
    def __init__(self, editors, current, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Karşılaştır")
        self.editors = editors
        self.a = QComboBox()
        self.b = QComboBox()
        for ed in editors:
            label = ed.display_name() + (f"  —  {os.path.dirname(ed.file_path)}" if ed.file_path else "")
            self.a.addItem(label)
            self.b.addItem(label)
        ia = editors.index(current) if current in editors else 0
        self.a.setCurrentIndex(ia)
        self.b.setCurrentIndex(1 if ia == 0 and len(editors) > 1 else 0)
        self.side = QCheckBox("Yan yana göster (iki görünümde, senkron kaydırma)")
        self.side.setChecked(True)
        form = QFormLayout()
        form.addRow("Eski:", self.a)
        form.addRow("Yeni:", self.b)
        form.addRow("", self.side)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Karşılaştır")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(bb)

    def selection(self):
        return self.editors[self.a.currentIndex()], self.editors[self.b.currentIndex()], self.side.isChecked()


# ===================================================================== Sütun Düzenleyici
class ColumnEditorDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Sütun Düzenleyici")
        self.rb_text = QRadioButton("Eklenecek metin")
        self.rb_num = QRadioButton("Eklenecek sayı")
        self.rb_text.setChecked(True)
        self.text = QLineEdit()
        self.start = QSpinBox()
        self.start.setRange(-10**9, 10**9)
        self.start.setValue(1)
        self.inc = QSpinBox()
        self.inc.setRange(-10**6, 10**6)
        self.inc.setValue(1)
        self.rep = QSpinBox()
        self.rep.setRange(1, 10**6)
        self.rep.setValue(1)
        self.lead = QComboBox()
        self.lead.addItems(["Yok", "Sıfırlarla doldur", "Boşluklarla doldur"])
        self.fmt = QComboBox()
        self.fmt.addItems(["Ondalık", "Onaltılık (Hex)", "Sekizlik", "İkilik"])

        g = QGridLayout()
        g.addWidget(self.rb_text, 0, 0)
        g.addWidget(self.text, 0, 1)
        g.addWidget(self.rb_num, 1, 0)
        num = QFormLayout()
        num.addRow("Başlangıç:", self.start)
        num.addRow("Artış:", self.inc)
        num.addRow("Tekrar:", self.rep)
        num.addRow("Baştaki:", self.lead)
        num.addRow("Biçim:", self.fmt)
        box = QGroupBox()
        box.setLayout(num)
        g.addWidget(box, 2, 0, 1, 2)
        info = QLabel("İmleçten belge sonuna kadar (veya seçili satırlarda) imlecin sütununa eklenir.\n"
                      "İpucu: ⌥ + sürükleyerek blok seçim yapabilirsiniz.")
        info.setStyleSheet("color: gray")
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Uygula")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(g)
        lay.addWidget(info)
        lay.addWidget(bb)
        self.rb_text.toggled.connect(lambda on: (self.text.setEnabled(on), box.setEnabled(not on)))
        box.setEnabled(False)

    def generator(self):
        if self.rb_text.isChecked():
            t = self.text.text()
            return lambda n: [t] * n
        start, inc, rep = self.start.value(), self.inc.value(), self.rep.value()
        base = {0: 10, 1: 16, 2: 8, 3: 2}[self.fmt.currentIndex()]

        def fmt(v):
            if base == 10:
                return str(v)
            prefix = "-" if v < 0 else ""
            v = abs(v)
            return prefix + {16: f"{v:X}", 8: f"{v:o}", 2: f"{v:b}"}[base]

        def gen(n):
            vals = [fmt(start + (i // rep) * inc) for i in range(n)]
            w = max((len(v) for v in vals), default=0)
            if self.lead.currentIndex() == 1:
                vals = [v.zfill(w) for v in vals]
            elif self.lead.currentIndex() == 2:
                vals = [v.rjust(w) for v in vals]
            return vals
        return gen


# ===================================================================== Makro çalıştır
class MacroRunDialog(QDialog):
    def __init__(self, macro_names, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Makroyu Çoklu Çalıştır")
        self.combo = QComboBox()
        self.combo.addItem("Geçerli kaydedilmiş makro", "")
        for n in macro_names:
            self.combo.addItem(n, n)
        self.rb_times = QRadioButton("Çalıştırma sayısı:")
        self.times = QSpinBox()
        self.times.setRange(1, 100000)
        self.times.setValue(1)
        self.rb_eof = QRadioButton("Dosya sonuna kadar çalıştır")
        self.rb_times.setChecked(True)
        g = QGridLayout()
        g.addWidget(QLabel("Makro:"), 0, 0)
        g.addWidget(self.combo, 0, 1)
        g.addWidget(self.rb_times, 1, 0)
        g.addWidget(self.times, 1, 1)
        g.addWidget(self.rb_eof, 2, 0, 1, 2)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Çalıştır")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(g)
        lay.addWidget(bb)


# ===================================================================== Çalıştır
RUN_VARS = """Değişkenler:
$(FULL_CURRENT_PATH)  tam yol        $(CURRENT_DIRECTORY)  klasör
$(FILE_NAME)  dosya adı             $(NAME_PART)  uzantısız ad
$(EXT_PART)  uzantı                 $(CURRENT_WORD)  seçili kelime
$(CURRENT_LINE)  satır no           $(CURRENT_COLUMN)  sütun no"""


class RunDialog(QDialog):
    def __init__(self, history, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Çalıştır…")
        self.cmd = QComboBox()
        self.cmd.setEditable(True)
        self.cmd.addItems(history)
        self.cmd.setMinimumWidth(520)
        self.cmd.setCurrentText(history[0] if history else 'python3 "$(FULL_CURRENT_PATH)"')
        self.to_panel = QCheckBox("Çıktıyı Çıktı panelinde göster (işaretsizse arka planda çalışır)")
        self.to_panel.setChecked(True)
        vars_lbl = QLabel(RUN_VARS)
        f = QFont("Menlo", 11)
        f.setStyleHint(QFont.StyleHint.Monospace)
        vars_lbl.setFont(f)
        vars_lbl.setStyleSheet("color: gray")
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Çalıştır")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Çalıştırılacak komut:"))
        lay.addWidget(self.cmd)
        lay.addWidget(self.to_panel)
        lay.addWidget(vars_lbl)
        lay.addWidget(bb)


def expand_run_vars(cmd, ed):
    path = ed.file_path or ""
    name = os.path.basename(path)
    stem, ext = os.path.splitext(name)
    line, col = ed.getCursorPosition()
    repl = {
        "FULL_CURRENT_PATH": path, "CURRENT_DIRECTORY": os.path.dirname(path),
        "FILE_NAME": name, "NAME_PART": stem, "EXT_PART": ext.lstrip("."),
        "CURRENT_WORD": ed.current_word(), "CURRENT_LINE": str(line + 1),
        "CURRENT_COLUMN": str(col + 1),
    }
    # Değerler kabuk için tırnaklanır: dosya adı veya seçili metin komut enjekte edemez.
    # Kullanıcı "$(X)" ya da '$(X)' şeklinde tırnak koymuşsa onlar da yutulur.
    def sub(m):
        key = m.group(2)
        if key not in repl:
            return m.group(0)
        return shlex.quote(repl[key])
    return re.sub(r"([\"']?)\$\((\w+)\)\1", sub, cmd)


RUNNERS = {
    "Python": 'python3 -u "{f}"', "JavaScript": 'node "{f}"', "TypeScript": 'npx -y tsx "{f}"',
    "Bash / Shell": 'bash "{f}"', "HTML / PHP": 'php "{f}"', "Ruby": 'ruby "{f}"',
    "Perl": 'perl "{f}"', "Lua": 'lua "{f}"', "Go": 'go run "{f}"', "Swift": 'swift "{f}"',
    "Rust": 'rustc "{f}" -o "/tmp/{s}" && "/tmp/{s}"', "Java": 'java "{f}"',
    "C / C++": 'c++ -std=c++17 "{f}" -o "/tmp/{s}" && "/tmp/{s}"',
    "Kotlin": 'kotlinc -script "{f}"', "SQL": 'sqlite3 < "{f}"', "Makefile": 'make -f "{f}"',
}


def runner_for(ed):
    if not ed.file_path:
        return None
    tmpl = RUNNERS.get(ed.language)
    if ed.language == "C / C++" and ed.file_path.endswith(".c"):
        tmpl = 'cc "{f}" -o "/tmp/{s}" && "/tmp/{s}"'
    if ed.language == "HTML / PHP" and not ed.file_path.endswith(".php"):
        return "open " + shlex.quote(ed.file_path)
    if not tmpl:
        return None
    stem = re.sub(r"[^\w.-]", "_", os.path.splitext(os.path.basename(ed.file_path))[0]) or "program"
    # şablondaki "{f}" ve "/tmp/{s}" tırnaklı yerleri güvenli tırnaklanmış değerlerle değiştir
    out = tmpl.replace('"{f}"', shlex.quote(ed.file_path))
    out = out.replace('"/tmp/{s}"', shlex.quote(f"/tmp/macpad-{os.getuid()}-{stem}"))
    return out


# ===================================================================== Kısayol Eşleyici
class ShortcutMapper(QDialog):
    def __init__(self, registry, defaults, parent=None):
        """registry: {id: QAction}, defaults: {id: [str]}"""
        super().__init__(parent)
        self.setWindowTitle("Kısayol Eşleyici")
        self.resize(720, 560)
        self.registry = registry
        self.defaults = defaults
        self.current = {k: [s.toString(QKeySequence.SequenceFormat.PortableText) for s in a.shortcuts()]
                        for k, a in registry.items()}
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Komut veya kısayol ara…")
        self.filter.textChanged.connect(self._fill)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Menü", "Komut", "Kısayol"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.cellDoubleClicked.connect(lambda r, c: self._edit())
        self.edit_btn = QPushButton("Değiştir…")
        self.clear_btn = QPushButton("Temizle")
        self.reset_btn = QPushButton("Varsayılana Dön")
        self.reset_all_btn = QPushButton("Tümünü Sıfırla")
        self.edit_btn.clicked.connect(self._edit)
        self.clear_btn.clicked.connect(self._clear)
        self.reset_btn.clicked.connect(self._reset)
        self.reset_all_btn.clicked.connect(self._reset_all)
        self.conflict = QLabel("")
        self.conflict.setStyleSheet("color: #D32F2F")
        btns = QHBoxLayout()
        for b in (self.edit_btn, self.clear_btn, self.reset_btn, self.reset_all_btn):
            btns.addWidget(b)
        btns.addStretch(1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Kaydet")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("İptal")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.filter)
        lay.addWidget(self.table)
        lay.addLayout(btns)
        lay.addWidget(self.conflict)
        lay.addWidget(bb)
        self._fill()

    def _keys(self):
        return sorted(self.registry, key=lambda k: k.casefold())

    def _fill(self, *_):
        q = self.filter.text().casefold()
        rows = []
        for k in self._keys():
            menu, _, cmd = k.rpartition("/")
            sc = ", ".join(self._native(s) for s in self.current[k])
            if q and q not in k.casefold() and q not in sc.casefold():
                continue
            rows.append((k, menu, cmd, sc))
        self.table.setRowCount(len(rows))
        for r, (k, menu, cmd, sc) in enumerate(rows):
            for c, val in enumerate((menu, cmd, sc)):
                it = QTableWidgetItem(val)
                it.setData(Qt.ItemDataRole.UserRole, k)
                self.table.setItem(r, c, it)
        self._check_conflicts()

    @staticmethod
    def _native(s):
        return QKeySequence(s).toString(QKeySequence.SequenceFormat.NativeText)

    def _sel_key(self):
        r = self.table.currentRow()
        if r < 0:
            return None
        return self.table.item(r, 0).data(Qt.ItemDataRole.UserRole)

    def _edit(self):
        k = self._sel_key()
        if not k:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Kısayol: " + k.rpartition("/")[2])
        kse = QKeySequenceEdit()
        if self.current[k]:
            kse.setKeySequence(QKeySequence(self.current[k][0]))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Yeni tuş birleşimine basın:"))
        lay.addWidget(kse)
        lay.addWidget(bb)
        if dlg.exec():
            seq = kse.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
            self.current[k] = [seq] if seq else []
            self._fill()

    def _clear(self):
        k = self._sel_key()
        if k:
            self.current[k] = []
            self._fill()

    def _reset(self):
        k = self._sel_key()
        if k:
            self.current[k] = list(self.defaults.get(k, []))
            self._fill()

    def _reset_all(self):
        self.current = {k: list(self.defaults.get(k, [])) for k in self.registry}
        self._fill()

    def _check_conflicts(self):
        seen, dup = {}, []
        for k, seqs in self.current.items():
            for s in seqs:
                if s in seen and seen[s] != k:
                    dup.append(f"{self._native(s)}: {seen[s].rpartition('/')[2]} ↔ {k.rpartition('/')[2]}")
                seen[s] = k
        self.conflict.setText(("Çakışan kısayollar: " + "; ".join(dup[:4])) if dup else "")

    def overrides(self):
        """Varsayılandan farklı olanları döndürür."""
        return {k: v for k, v in self.current.items() if v != self.defaults.get(k, [])}


# ===================================================================== Stil Yapılandırıcı
SAMPLE = '''# Örnek kod — tema önizleme
import os

class Selam:
    """Belge dizesi"""
    def __init__(self, ad: str, yas=42):
        self.ad = ad  # yorum
        print(f"Merhaba {ad}!", yas * 1.5)

@dekorator
def topla(a, b):
    return a + b if a > 0 else None
'''


class StyleConfigurator(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Stil Yapılandırıcı")
        self.resize(760, 480)
        self.list = QListWidget()
        for name in themes.THEMES:
            self.list.addItem(name)
        cur = cfg.get("theme") or themes.DEFAULT_THEME
        items = self.list.findItems(cur, Qt.MatchFlag.MatchExactly)
        if items:
            self.list.setCurrentItem(items[0])
        self.font_cb = QFontComboBox()
        self.font_cb.setFontFilters(QFontComboBox.FontFilter.MonospacedFonts)
        self.font_cb.setCurrentFont(QFont(cfg.get("font_family")))
        self.size_sb = QSpinBox()
        self.size_sb.setRange(6, 72)
        self.size_sb.setValue(cfg.get("font_size"))

        from .editor import Editor

        class _PreviewCfg:
            def __init__(s, base):
                s.base = base
                s.over = {}

            def get(s, k):
                return s.over.get(k, s.base.get(k))

            def set(s, k, v):
                s.over[k] = v
        self.pcfg = _PreviewCfg(cfg)
        self.preview = Editor(self.pcfg, self)
        self.preview.setText(SAMPLE)
        self.preview.set_language("Python")
        self.preview.setReadOnly(True)
        self.preview.setSelection(4, 6, 4, 11)
        Editor._untitled_counter -= 1

        left = QVBoxLayout()
        left.addWidget(QLabel("Tema:"))
        left.addWidget(self.list)
        form = QFormLayout()
        form.addRow("Yazı tipi:", self.font_cb)
        form.addRow("Punto:", self.size_sb)
        left.addLayout(form)
        body = QHBoxLayout()
        lw = QWidget()
        lw.setLayout(left)
        lw.setMaximumWidth(260)
        body.addWidget(lw)
        body.addWidget(self.preview, 1)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Uygula ve Kapat")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("İptal")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(body)
        lay.addWidget(bb)
        self.list.currentTextChanged.connect(self._update)
        self.font_cb.currentFontChanged.connect(self._update)
        self.size_sb.valueChanged.connect(self._update)
        self._update()

    def _update(self, *_):
        item = self.list.currentItem()
        self.pcfg.set("theme", item.text() if item else themes.DEFAULT_THEME)
        self.pcfg.set("font_family", self.font_cb.currentFont().family())
        self.pcfg.set("font_size", self.size_sb.value())
        self.preview.set_language("Python")

    def save(self):
        for k in ("theme", "font_family", "font_size"):
            self.cfg.set(k, self.pcfg.get(k))


# ===================================================================== Tercihler (gelişmiş)
class PreferencesDialog(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Tercihler")
        self.resize(560, 460)
        tabs = QTabWidget()
        self.w = {}

        def chk(key, text):
            c = QCheckBox(text)
            c.setChecked(cfg.get(key))
            self.w[key] = c
            return c

        def spin(key, lo, hi):
            s = QSpinBox()
            s.setRange(lo, hi)
            s.setValue(cfg.get(key))
            self.w[key] = s
            return s

        def combo(key, items):
            c = QComboBox()
            c.addItems(items)
            cur = cfg.get(key)
            if cur in items:
                c.setCurrentText(cur)
            self.w[key] = c
            return c

        # Genel
        p = QWidget()
        f = QFormLayout(p)
        f.addRow("Arayüz stili:", combo("ui_style", ["Modern", "Sistem"]))
        f.addRow("Simge seti:", combo("icon_style", ["Modern", "Renkli"]))
        f.addRow(chk("accent_statusbar", "Renkli durum çubuğu (tema vurgu rengi)"))
        f.addRow(chk("toolbar", "Araç çubuğunu göster"))
        f.addRow(chk("toolbar_big", "Büyük araç çubuğu simgeleri"))
        f.addRow(chk("statusbar", "Durum çubuğunu göster"))
        f.addRow(chk("dbl_click_close_tab", "Sekmeye çift tıklayınca kapat"))
        f.addRow(chk("turkish_case", "Türkçe büyük/küçük harf dönüşümü (i ↔ İ, ı ↔ I)"))
        tabs.addTab(p, "Genel")

        # Düzenleme
        p = QWidget()
        f = QFormLayout(p)
        f.addRow("Sekme genişliği:", spin("tab_width", 1, 16))
        f.addRow(chk("use_tabs", "Girintide Tab karakteri kullan (boşluk yerine)"))
        f.addRow(chk("auto_close", "Parantez ve tırnakları otomatik kapat"))
        f.addRow(chk("caret_line", "Geçerli satırı vurgula"))
        f.addRow("İmleç kalınlığı:", spin("caret_width", 1, 4))
        f.addRow("Dikey kenar çizgisi (sütun, 0 = kapalı):", spin("edge_column", 0, 500))
        f.addRow(chk("bookmark_margin", "Yer imi kenar boşluğunu göster"))
        f.addRow(chk("fold_margin", "Kod katlama kenar boşluğunu göster"))
        from .editor import FOLD_STYLES
        f.addRow("Katlama işareti:", combo("fold_style", FOLD_STYLES))
        tabs.addTab(p, "Düzenleme")

        # Yeni Belge
        p = QWidget()
        f = QFormLayout(p)
        from .textio import ENCODINGS
        f.addRow("Satır sonu:", combo("default_eol", ["LF", "CRLF", "CR"]))
        f.addRow("Kodlama:", combo("default_encoding", list(ENCODINGS)))
        langs = [languages.PLAIN] + sorted(n for n in languages.LANGUAGES if n != languages.PLAIN)
        f.addRow("Varsayılan dil:", combo("default_language", langs))
        tabs.addTab(p, "Yeni Belge")

        # Otomatik Tamamlama + Arama
        p = QWidget()
        f = QFormLayout(p)
        f.addRow(chk("autocomplete", "Kelime tamamlamayı etkinleştir"))
        f.addRow("Kaç harften sonra:", spin("ac_threshold", 1, 10))
        f.addRow(chk("smart_highlight", "Akıllı vurgulama (seçili kelimenin tüm geçişleri)"))
        f.addRow(chk("smart_match_case", "Akıllı vurgulamada büyük/küçük harf duyarlı"))
        tabs.addTab(p, "Tamamlama / Arama")

        # Yedekleme
        p = QWidget()
        f = QFormLayout(p)
        f.addRow(chk("remember_session", "Oturumu ve kaydedilmemiş değişiklikleri hatırla"))
        f.addRow(chk("plugins_enabled", "Eklentileri yükle (yeniden başlatınca)"))
        f.addRow("Otomatik yedek aralığı (sn):", spin("autosave_secs", 5, 3600))
        tabs.addTab(p, "Yedekleme")

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Tamam")
        bb.button(QDialogButtonBox.StandardButton.Cancel).setText("İptal")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(bb)

    def save(self):
        for k, w in self.w.items():
            if isinstance(w, QCheckBox):
                self.cfg.set(k, w.isChecked())
            elif isinstance(w, QSpinBox):
                self.cfg.set(k, w.value())
            elif isinstance(w, QComboBox):
                self.cfg.set(k, w.currentText())


# ===================================================================== Sonuç penceresi
def show_text_result(parent, title, text):
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.resize(560, 220)
    te = QPlainTextEdit(text)
    te.setReadOnly(True)
    f = QFont("Menlo", 12)
    f.setStyleHint(QFont.StyleHint.Monospace)
    te.setFont(f)
    copy = QPushButton("Panoya Kopyala")
    copy.clicked.connect(lambda: QApplication.clipboard().setText(text))
    close = QPushButton("Kapat")
    close.clicked.connect(dlg.accept)
    h = QHBoxLayout()
    h.addStretch(1)
    h.addWidget(copy)
    h.addWidget(close)
    lay = QVBoxLayout(dlg)
    lay.addWidget(te)
    lay.addLayout(h)
    dlg.exec()
