"""Arama sonuçları paneli (Notepad++ 'Search results' penceresi gibi)."""
import html
import weakref

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QBrush, QFont
from PyQt6.QtWidgets import QDockWidget, QTreeWidget, QTreeWidgetItem, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton

ROLE = Qt.ItemDataRole.UserRole


class ResultsPanel(QDockWidget):
    def __init__(self, window):
        super().__init__("Arama Sonuçları", window)
        self.win = window
        self.setObjectName("ResultsPanel")
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setUniformRowHeights(True)
        self.tree.itemActivated.connect(self._activate)
        self.tree.itemDoubleClicked.connect(self._activate)
        self.summary = QLabel("")
        clear = QPushButton("Temizle")
        clear.clicked.connect(self.tree.clear)
        collapse = QPushButton("Daralt")
        collapse.clicked.connect(self.tree.collapseAll)
        expand = QPushButton("Genişlet")
        expand.clicked.connect(self.tree.expandAll)
        top = QHBoxLayout()
        top.setContentsMargins(4, 2, 4, 2)
        top.addWidget(self.summary, 1)
        for b in (expand, collapse, clear):
            top.addWidget(b)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(top)
        lay.addWidget(self.tree)
        self.setWidget(w)
        self._search_item = None

    def begin(self, title):
        for i in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(i).setExpanded(False)
        self._search_item = QTreeWidgetItem([title])
        f = self._search_item.font(0)
        f.setBold(True)
        self._search_item.setFont(0, f)
        self._search_item.setForeground(0, QBrush(QColor("#1565C0")))
        self.tree.insertTopLevelItem(0, self._search_item)
        self._search_item.setExpanded(True)
        self.summary.setText("Aranıyor…")
        self.show()
        self.raise_()

    def add_file(self, path, results, editor=None):
        if self._search_item is None:
            self.begin("Sonuçlar")
        fitem = QTreeWidgetItem([f"{path}  ({len(results)} eşleşme)"])
        fitem.setForeground(0, QBrush(QColor("#2E7D32")))
        fitem.setData(0, ROLE, None)
        mono = QFont("Menlo")
        mono.setStyleHint(QFont.StyleHint.Monospace)
        children = []
        ref = weakref.ref(editor) if editor is not None else None
        for ln, col, length, text in results:
            shown = text.strip()
            if len(shown) > 400:
                shown = shown[:400] + "…"
            it = QTreeWidgetItem([f"Satır {ln}:  {shown}"])
            it.setFont(0, mono)
            it.setData(0, ROLE, (path, ln, col, length, ref))
            it.setToolTip(0, html.escape(text[:1000]))
            children.append(it)
        fitem.addChildren(children)
        self._search_item.addChild(fitem)
        fitem.setExpanded(True)

    def finish(self, total, summary):
        if self._search_item is not None:
            self._search_item.setText(0, self._search_item.text(0) + f"  —  {summary}")
        self.summary.setText(summary)

    def _activate(self, item, _col=0):
        data = item.data(0, ROLE)
        if not data:
            return
        path, ln, col, length, ref = data
        ed = ref() if ref is not None else None
        if ed is not None and self.win.index_of(ed) >= 0:
            self.win.activate_editor(ed)
        else:
            ed = self.win.open_file(path)
        if ed is None:
            return
        ed.goto_line(ln)
        line_text = ed.text(ln - 1)
        if col + length <= len(line_text):
            ed.setSelection(ln - 1, col, ln - 1, col + length)
        ed.setFocus()
