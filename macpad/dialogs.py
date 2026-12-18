"""Bul/Değiştir/Dosyalarda Bul penceresi ve Tercihler."""
import html
import os
import re

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QComboBox, QPushButton,
    QCheckBox, QRadioButton, QButtonGroup, QGroupBox, QTabBar, QFileDialog,
    QLineEdit, QToolButton, QWidget,
)

from . import search
from .config import push_history


def _history_combo(items):
    cb = QComboBox()
    cb.setEditable(True)
    cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    cb.addItems(items)
    cb.setCurrentText("")
    cb.setMinimumWidth(380)
    return cb


class FindDialog(QDialog):
    TAB_FIND, TAB_REPLACE, TAB_FIF = 0, 1, 2

    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.cfg = window.cfg
        self.worker = None
        self.setWindowTitle("Bul")
        self.setWindowFlag(Qt.WindowType.Tool, True)
        self.setModal(False)

        self.tabs = QTabBar()
        self.tabs.addTab("Bul")
        self.tabs.addTab("Değiştir")
        self.tabs.addTab("Dosyalarda Bul")
        self.tabs.currentChanged.connect(self._on_tab)

        self.find_cb = _history_combo(self.cfg.get("find_history"))
        self.repl_cb = _history_combo(self.cfg.get("replace_history"))
        self.filter_cb = _history_combo(self.cfg.get("fif_filters") or ["*.*"])
        self.filter_cb.setCurrentText((self.cfg.get("fif_filters") or ["*.*"])[0])
        self.filter_cb.setToolTip("Örn: *.py *.txt  — hariç tutmak için: !*.min.js")
        self.dir_cb = _history_combo(self.cfg.get("fif_dirs"))
        self.dir_btn = QPushButton("…")
        self.dir_btn.setFixedWidth(36)
        self.dir_btn.clicked.connect(self._pick_dir)

        grid = QGridLayout()
        self.lbl_repl, self.lbl_filter, self.lbl_dir = QLabel("Yeni değer:"), QLabel("Filtreler:"), QLabel("Dizin:")
        grid.addWidget(QLabel("Aranan:"), 0, 0)
        grid.addWidget(self.find_cb, 0, 1, 1, 2)
        grid.addWidget(self.lbl_repl, 1, 0)
        grid.addWidget(self.repl_cb, 1, 1, 1, 2)
        grid.addWidget(self.lbl_filter, 2, 0)
        grid.addWidget(self.filter_cb, 2, 1, 1, 2)
        grid.addWidget(self.lbl_dir, 3, 0)
        grid.addWidget(self.dir_cb, 3, 1)
        grid.addWidget(self.dir_btn, 3, 2)

        # Seçenekler
        self.chk_whole = QCheckBox("Yalnızca tam kelime")
        self.chk_case = QCheckBox("Büyük/küçük harf duyarlı")
        self.chk_wrap = QCheckBox("Başa dön")
        self.chk_wrap.setChecked(True)
        self.chk_sub = QCheckBox("Alt klasörlerde de ara")
        self.chk_sub.setChecked(True)
        self.chk_hidden = QCheckBox("Gizli klasör/dosyalar")
        self.chk_bookmark = QCheckBox("İşaretlerken satıra yer imi koy")
        opts = QVBoxLayout()
        for w in (self.chk_whole, self.chk_case, self.chk_wrap, self.chk_sub, self.chk_hidden,
                  self.chk_bookmark):
            opts.addWidget(w)

        mode_box = QGroupBox("Arama kipi")
        self.rb_normal = QRadioButton("Normal")
        self.rb_ext = QRadioButton("Genişletilmiş (\\n, \\r, \\t, \\0, \\x..)")
        self.rb_regex = QRadioButton("Düzenli ifade (regex)")
        self.rb_normal.setChecked(True)
        self.mode_group = QButtonGroup(self)
        for i, rb in enumerate((self.rb_normal, self.rb_ext, self.rb_regex)):
            self.mode_group.addButton(rb, i)
        ml = QVBoxLayout(mode_box)
        for rb in (self.rb_normal, self.rb_ext, self.rb_regex):
            ml.addWidget(rb)

        left = QVBoxLayout()
        left.addLayout(grid)
        bottom = QHBoxLayout()
        bottom.addLayout(opts)
        bottom.addWidget(mode_box)
        left.addLayout(bottom)
        left.addStretch(1)

        # Butonlar
        self.btn_next = QPushButton("Sonrakini Bul")
        self.btn_prev = QPushButton("Öncekini Bul")
        self.btn_count = QPushButton("Say")
        self.btn_mark = QPushButton("Tümünü İşaretle")
        self.btn_clear = QPushButton("İşaretleri Temizle")
        self.btn_all_cur = QPushButton("Geçerli Belgede Tümünü Bul")
        self.btn_all_open = QPushButton("Tüm Açık Belgelerde Bul")
        self.btn_replace = QPushButton("Değiştir")
        self.btn_replace_all = QPushButton("Tümünü Değiştir")
        self.btn_replace_open = QPushButton("Tüm Açık Belgelerde Değiştir")
        self.btn_fif = QPushButton("Tümünü Bul")
        self.btn_stop = QPushButton("Durdur")
        self.btn_close = QPushButton("Kapat")

        self.btn_next.clicked.connect(lambda: self.find_next(True))
        self.btn_prev.clicked.connect(lambda: self.find_next(False))
        self.btn_count.clicked.connect(self._count)
        self.btn_mark.clicked.connect(self._mark)
        self.btn_clear.clicked.connect(self._clear_marks)
        self.btn_all_cur.clicked.connect(lambda: self._find_all(False))
        self.btn_all_open.clicked.connect(lambda: self._find_all(True))
        self.btn_replace.clicked.connect(self._replace)
        self.btn_replace_all.clicked.connect(lambda: self._replace_all(False))
        self.btn_replace_open.clicked.connect(lambda: self._replace_all(True))
        self.btn_fif.clicked.connect(self._find_in_files)
        self.btn_stop.clicked.connect(self._stop_fif)
        self.btn_close.clicked.connect(self.hide)

        self.btn_col = QVBoxLayout()
        for b in (self.btn_next, self.btn_prev, self.btn_count, self.btn_mark, self.btn_clear,
                  self.btn_all_cur, self.btn_all_open, self.btn_replace, self.btn_replace_all,
                  self.btn_replace_open, self.btn_fif, self.btn_stop):
            self.btn_col.addWidget(b)
        self.btn_col.addStretch(1)
        self.btn_col.addWidget(self.btn_close)

        body = QHBoxLayout()
        body.addLayout(left, 1)
        body.addLayout(self.btn_col)

        self.status = QLabel("")
        self.status.setWordWrap(True)

        root = QVBoxLayout(self)
        root.addWidget(self.tabs)
        root.addLayout(body)
        root.addWidget(self.status)

        self.btn_next.setDefault(True)
        self._on_tab(0)

    # ------------------------------------------------------------ yardımcılar
    def open_tab(self, tab):
        self.tabs.setCurrentIndex(tab)
        self._on_tab(tab)
        ed = self.win.current_editor()
        if ed is not None:
            sel = ed.selectedText()
            if sel and "\n" not in sel and len(sel) < 300:
                self.find_cb.setCurrentText(sel)
            if tab == self.TAB_FIF and not self.dir_cb.currentText():
                if ed.file_path:
                    self.dir_cb.setCurrentText(os.path.dirname(ed.file_path))
        if tab == self.TAB_FIF and not self.dir_cb.currentText():
            self.dir_cb.setCurrentText(os.path.expanduser("~"))
        self.status.setText("")
        self.show()
        self.raise_()
        self.activateWindow()
        self.find_cb.setFocus()
        self.find_cb.lineEdit().selectAll()

    def _on_tab(self, i):
        titles = ["Bul", "Değiştir", "Dosyalarda Bul"]
        self.setWindowTitle(titles[i])
        is_find, is_repl, is_fif = i == 0, i == 1, i == 2
        for w in (self.lbl_repl, self.repl_cb):
            w.setVisible(is_repl)
        for w in (self.lbl_filter, self.filter_cb, self.lbl_dir, self.dir_cb, self.dir_btn,
                  self.chk_sub, self.chk_hidden):
            w.setVisible(is_fif)
        self.chk_wrap.setVisible(not is_fif)
        self.chk_bookmark.setVisible(is_find)
        for b in (self.btn_prev, self.btn_count, self.btn_mark, self.btn_clear,
                  self.btn_all_cur, self.btn_all_open):
            b.setVisible(is_find)
        self.btn_next.setVisible(not is_fif)
        for b in (self.btn_replace, self.btn_replace_all, self.btn_replace_open):
            b.setVisible(is_repl)
        self.btn_fif.setVisible(is_fif)
        self.btn_stop.setVisible(is_fif)
        self.btn_stop.setEnabled(self.worker is not None)
        (self.btn_fif if is_fif else self.btn_next).setDefault(True)
        self.adjustSize()

    def _pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Dizin seç", self.dir_cb.currentText() or os.path.expanduser("~"))
        if d:
            self.dir_cb.setCurrentText(d)

    def params(self):
        return search.SearchParams(
            pattern=self.find_cb.currentText(),
            replacement=self.repl_cb.currentText(),
            mode=self.mode_group.checkedId(),
            case=self.chk_case.isChecked(),
            whole=self.chk_whole.isChecked(),
            wrap=self.chk_wrap.isChecked(),
        )

    def _remember(self):
        for key, cb in (("find_history", self.find_cb), ("replace_history", self.repl_cb)):
            txt = cb.currentText()
            if txt:
                push_history(self.cfg, key, txt)
                idx = cb.findText(txt)
                if idx >= 0:
                    cb.removeItem(idx)
                cb.insertItem(0, txt)
                cb.setCurrentIndex(0)

    def _validated(self):
        p = self.params()
        if not p.pattern:
            self._msg("Aranacak metni girin.", error=True)
            return None
        try:
            p.regex()
        except re.error as e:
            self._msg(f"Geçersiz düzenli ifade: {e}", error=True)
            return None
        self._remember()
        return p

    def _msg(self, text, error=False):
        color = "#D32F2F" if error else "#2E7D32"
        self.status.setText(f'<span style="color:{color}">{html.escape(text)}</span>')
        self.win.statusBar().showMessage(text, 5000)

    # ------------------------------------------------------------ eylemler
    def has_pattern(self):
        return bool(self.find_cb.currentText())

    def find_next(self, forward=True):
        ed = self.win.current_editor()
        p = self._validated()
        if ed is None or p is None:
            return
        found, wrapped = search.find_in_editor(ed, p, forward)
        if not found:
            self._msg(f"Bulunamadı: “{p.pattern}”", error=True)
            self.win.app_beep()
        elif wrapped:
            self._msg("Belgenin " + ("başına" if forward else "sonuna") + " dönüldü.")
        else:
            self.status.setText("")

    def _count(self):
        ed = self.win.current_editor()
        p = self._validated()
        if ed and p:
            self._msg(f"{search.count(ed, p)} eşleşme.")

    def _mark(self):
        ed = self.win.current_editor()
        p = self._validated()
        if ed and p:
            n = ed.mark_all(p.regex(), bookmark=self.chk_bookmark.isChecked())
            self._msg(f"{n} eşleşme işaretlendi.")

    def _clear_marks(self):
        ed = self.win.current_editor()
        if ed:
            ed.clear_marks()
            self.status.setText("")

    def _find_all(self, all_open):
        p = self._validated()
        if not p:
            return
        rx = p.regex()
        editors = self.win.all_editors() if all_open else [self.win.current_editor()]
        panel = self.win.results_panel
        panel.begin(f"Ara: “{p.pattern}”")
        total = 0
        for ed in editors:
            if ed is None:
                continue
            res = search.find_all_lines(ed.text(), rx)
            if res:
                panel.add_file(ed.file_path or ed.untitled_name, res, editor=ed)
                total += len(res)
        panel.finish(total, f"{total} eşleşme")
        self._msg(f"{total} eşleşme bulundu.")

    def _replace(self):
        ed = self.win.current_editor()
        p = self._validated()
        if not ed or not p:
            return
        replaced, found = search.replace_current(ed, p)
        if not found and not replaced:
            self._msg("Bulunamadı.", error=True)
        elif not found:
            self._msg("Değiştirildi. Başka eşleşme yok.")
        else:
            self.status.setText("")

    def _replace_all(self, all_open):
        p = self._validated()
        if not p:
            return
        editors = self.win.all_editors() if all_open else [self.win.current_editor()]
        total, docs = 0, 0
        for ed in editors:
            if ed is None:
                continue
            n = search.replace_all(ed, p)
            if n:
                total += n
                docs += 1
        if all_open:
            self._msg(f"{docs} belgede toplam {total} değiştirme yapıldı.")
        else:
            self._msg(f"{total} değiştirme yapıldı.")

    def _find_in_files(self):
        p = self._validated()
        if not p:
            return
        root = os.path.expanduser(self.dir_cb.currentText().strip())
        if not os.path.isdir(root):
            self._msg("Dizin bulunamadı.", error=True)
            return
        filters = self.filter_cb.currentText().replace(";", " ").split()
        push_history(self.cfg, "fif_dirs", root)
        push_history(self.cfg, "fif_filters", self.filter_cb.currentText())
        self._stop_fif()
        panel = self.win.results_panel
        panel.begin(f"Dosyalarda ara: “{p.pattern}” — {root}")
        self.worker = search.FindInFilesWorker(root, filters, p, self.chk_sub.isChecked(),
                                               self.chk_hidden.isChecked(), self)
        self.worker.fileResults.connect(lambda path, res: panel.add_file(path, res))
        self.worker.progress.connect(lambda n: self._msg(f"Taranıyor… {n} dosya"))
        self.worker.done.connect(self._fif_done)
        self.btn_stop.setEnabled(True)
        self.btn_fif.setEnabled(False)
        self._msg("Taranıyor…")
        self.worker.start()

    def _fif_done(self, total, files, stopped):
        extra = " (durduruldu)" if stopped else ""
        self._msg(f"{files} dosyada {total} eşleşme{extra}.")
        self.win.results_panel.finish(total, f"{files} dosyada {total} eşleşme{extra}")
        self.btn_stop.setEnabled(False)
        self.btn_fif.setEnabled(True)
        if self.worker:
            self.worker.deleteLater()
        self.worker = None

    def _stop_fif(self):
        if self.worker is not None:
            self.worker.stop()
            self.worker.wait(3000)


class FindBar(QWidget):
    """Artımlı arama çubuğu (Notepad++ 'Incremental Search')."""

    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.setObjectName("FindBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Artımlı ara…")
        self.edit.setClearButtonEnabled(True)
        self.edit.setMinimumWidth(260)
        self.edit.textChanged.connect(self._search)
        self.edit.returnPressed.connect(lambda: self.step(True))
        self.case = QCheckBox("Aa")
        self.case.setToolTip("Büyük/küçük harf duyarlı")
        self.case.toggled.connect(lambda _: self._search(self.edit.text()))
        self.hl = QCheckBox("Tümünü vurgula")
        self.hl.setChecked(True)
        self.hl.toggled.connect(lambda _: self._search(self.edit.text()))
        self.info = QLabel("")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 3, 6, 3)
        close = QToolButton()
        close.setText("✕")
        close.setAutoRaise(True)
        close.clicked.connect(self.close_bar)
        prev_b = QToolButton()
        prev_b.setText("▲")
        prev_b.setToolTip("Önceki")
        prev_b.clicked.connect(lambda: self.step(False))
        next_b = QToolButton()
        next_b.setText("▼")
        next_b.setToolTip("Sonraki")
        next_b.clicked.connect(lambda: self.step(True))
        lay.addWidget(close)
        lay.addWidget(QLabel("Bul:"))
        lay.addWidget(self.edit)
        lay.addWidget(prev_b)
        lay.addWidget(next_b)
        lay.addWidget(self.case)
        lay.addWidget(self.hl)
        lay.addWidget(self.info, 1)
        self.hide()

    def open_bar(self):
        ed = self.win.current_editor()
        if ed is not None and ed.hasSelectedText() and "\n" not in ed.selectedText():
            self.edit.setText(ed.selectedText())
        self.show()
        self.edit.setFocus()
        self.edit.selectAll()

    def close_bar(self):
        ed = self.win.current_editor()
        if ed is not None:
            ed.highlight_incremental(None)
            ed.setFocus()
        self.hide()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close_bar()
            return
        super().keyPressEvent(e)

    def _params(self):
        return search.SearchParams(self.edit.text(), case=self.case.isChecked(), wrap=True)

    def _search(self, text):
        ed = self.win.current_editor()
        if ed is None:
            return
        if not text:
            ed.highlight_incremental(None)
            self.info.setText("")
            self.edit.setStyleSheet("")
            return
        p = self._params()
        n = ed.highlight_incremental(p.regex() if self.hl.isChecked() else None)
        # aramayı seçimin başından yap ki yazdıkça aynı yerde kalsın
        start = ed.SendScintilla(2143)  # SCI_GETSELECTIONSTART
        ed.SendScintilla(2160, start, start)  # SCI_SETSEL
        found, _ = search.find_in_editor(ed, p, True)
        if not self.hl.isChecked():
            n = search.count(ed, p)
        self.edit.setStyleSheet("" if found else "background:#FFCDD2; color:#000")
        self.info.setText(f"{n} eşleşme" if found else "Bulunamadı")

    def step(self, forward):
        ed = self.win.current_editor()
        if ed is None or not self.edit.text():
            return
        found, wrapped = search.find_in_editor(ed, self._params(), forward)
        if wrapped:
            self.info.setText("Başa dönüldü")
