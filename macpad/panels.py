"""Yan/alt paneller: Klasör Çalışma Alanı, Fonksiyon Listesi, Belge Haritası, Belge Listesi, Çıktı."""
import html
import os
import re
import subprocess

from PyQt6.QtCore import Qt, QTimer, QDir, QProcess, QProcessEnvironment
from PyQt6.QtGui import QColor, QFont, QFileSystemModel, QTextCursor
from PyQt6.QtWidgets import (
    QDockWidget, QWidget, QVBoxLayout, QHBoxLayout, QTreeView, QTreeWidget, QTreeWidgetItem,
    QLineEdit, QToolButton, QComboBox, QFileDialog, QMenu, QListWidget, QListWidgetItem,
    QPlainTextEdit, QLabel, QInputDialog, QMessageBox, QApplication,
)
from PyQt6.Qsci import QsciScintilla, QsciScintillaBase as SB

from . import msgbox


def _tool_btn(text, tip, slot):
    b = QToolButton()
    b.setText(text)
    b.setToolTip(tip)
    b.setAutoRaise(True)
    b.clicked.connect(slot)
    return b


# ===================================================================== Klasör Çalışma Alanı
class FolderWorkspace(QDockWidget):
    def __init__(self, win):
        super().__init__("Klasör Çalışma Alanı", win)
        self.setObjectName("FolderWorkspace")
        self.win = win
        self.model = QFileSystemModel(self)
        self.model.setFilter(QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot | QDir.Filter.Hidden)
        self.model.setReadOnly(False)
        self.tree = QTreeView()
        self.tree.setModel(self.model)
        for c in (1, 2, 3):
            self.tree.hideColumn(c)
        self.tree.setHeaderHidden(True)
        self.tree.setAnimated(True)
        self.tree.doubleClicked.connect(self._open_index)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)

        self.root_cb = QComboBox()
        self.root_cb.setEditable(False)
        self.root_cb.currentIndexChanged.connect(self._root_changed)
        top = QHBoxLayout()
        top.setContentsMargins(2, 2, 2, 2)
        top.addWidget(self.root_cb, 1)
        top.addWidget(_tool_btn("＋", "Klasör ekle", self.add_folder))
        top.addWidget(_tool_btn("⟲", "Geçerli dosyanın klasörü", self.follow_current))
        top.addWidget(_tool_btn("✕", "Bu klasörü listeden kaldır", self._remove_root))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(top)
        lay.addWidget(self.tree)
        self.setWidget(w)

        roots = [r for r in win.cfg.get("fif_dirs") if os.path.isdir(r)]
        saved = win.cfg.get("workspace_dir")
        if saved and os.path.isdir(saved) and saved not in roots:
            roots.insert(0, saved)
        for r in roots[:10]:
            self.root_cb.addItem(os.path.basename(r) or r, r)
        if saved and os.path.isdir(saved):
            self.set_root(saved)

    def set_root(self, path):
        path = os.path.abspath(path)
        idx = self.root_cb.findData(path)
        if idx < 0:
            self.root_cb.insertItem(0, os.path.basename(path) or path, path)
            idx = 0
        self.root_cb.setCurrentIndex(idx)
        self.root_cb.setToolTip(path)

    def _root_changed(self, idx):
        path = self.root_cb.itemData(idx)
        if path and os.path.isdir(path):
            self.model.setRootPath(path)
            self.tree.setRootIndex(self.model.index(path))
            self.win.cfg.set("workspace_dir", path)
            self.root_cb.setToolTip(path)

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Klasörü Çalışma Alanı Olarak Aç",
                                             self.current_root() or os.path.expanduser("~"))
        if d:
            self.set_root(d)
            self.show()

    def _remove_root(self):
        i = self.root_cb.currentIndex()
        if i >= 0:
            self.root_cb.removeItem(i)

    def follow_current(self):
        ed = self.win.current_editor()
        if ed and ed.file_path:
            d = os.path.dirname(ed.file_path)
            if not self.current_root() or not ed.file_path.startswith(self.current_root()):
                self.set_root(d)
            idx = self.model.index(ed.file_path)
            self.tree.setCurrentIndex(idx)
            self.tree.scrollTo(idx)

    def current_root(self):
        return self.root_cb.currentData()

    def _path(self, index):
        return self.model.filePath(index) if index.isValid() else self.current_root()

    def _open_index(self, index):
        path = self.model.filePath(index)
        if os.path.isfile(path):
            self.win.open_file(path)

    def _menu(self, pos):
        index = self.tree.indexAt(pos)
        path = self._path(index)
        if not path:
            return
        folder = path if os.path.isdir(path) else os.path.dirname(path)
        m = QMenu(self)
        if os.path.isfile(path):
            m.addAction("Aç", lambda: self.win.open_file(path))
        m.addAction("Yeni Dosya…", lambda: self._new_file(folder))
        m.addAction("Yeni Klasör…", lambda: self._new_folder(folder))
        if index.isValid():
            m.addAction("Yeniden Adlandır", lambda: self.tree.edit(index))
            m.addAction("Çöp Kutusuna Taşı", lambda: self._trash(path))
        m.addSeparator()
        m.addAction("Bu Klasörde Bul…", lambda: self.win.find_in_folder(folder))
        m.addAction("Finder'da Göster", lambda: subprocess.run(["open", "-R", path], check=False))
        m.addAction("Terminal'de Aç", lambda: subprocess.run(["open", "-a", "Terminal", folder], check=False))
        m.addAction("Yolu Kopyala", lambda: QApplication.clipboard().setText(path))
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _new_file(self, folder):
        name, ok = QInputDialog.getText(self, "Yeni Dosya", "Dosya adı:")
        if ok and name.strip():
            p = os.path.join(folder, name.strip())
            if not os.path.exists(p):
                open(p, "w").close()
            self.win.open_file(p)

    def _new_folder(self, folder):
        name, ok = QInputDialog.getText(self, "Yeni Klasör", "Klasör adı:")
        if ok and name.strip():
            os.makedirs(os.path.join(folder, name.strip()), exist_ok=True)

    def _trash(self, path):
        r = msgbox.question(self, "Sil", f"“{os.path.basename(path)}” çöp kutusuna taşınsın mı?")
        if r != QMessageBox.StandardButton.Yes:
            return
        from PyQt6.QtCore import QFile
        ok = QFile.moveToTrash(path)
        if isinstance(ok, tuple):
            ok = ok[0]
        if not ok:
            msgbox.warning(self, "Sil", f"Çöp kutusuna taşınamadı:\n{path}")


# ===================================================================== Fonksiyon Listesi
_C_LIKE_FUNC = re.compile(
    r"^[ \t]*(?:[\w:<>\*&,\[\]~]+[ \t]+)+\*?&?(~?[A-Za-z_]\w*(?:::~?\w+)?)[ \t]*\([^;{}]*\)[^;{}]*\{?[ \t]*$")
_C_KEYWORDS = {"if", "for", "while", "switch", "return", "else", "catch", "sizeof", "do", "new", "delete"}

FUNC_PATTERNS = {
    "Python": [(re.compile(r"^(\s*)(?:async\s+)?def\s+(\w+)"), "ƒ"), (re.compile(r"^(\s*)class\s+(\w+)"), "C")],
    "JavaScript": [
        (re.compile(r"^(\s*)(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(\w+)"), "ƒ"),
        (re.compile(r"^(\s*)(?:export\s+)?(?:default\s+)?class\s+(\w+)"), "C"),
        (re.compile(r"^(\s*)(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:function|\([^)]*\)\s*=>|\w+\s*=>)"), "ƒ"),
        (re.compile(r"^(\s+)(?:static\s+)?(?:async\s+)?(?!if\b|for\b|while\b|switch\b|catch\b)(\w+)\s*\([^)]*\)\s*\{"), "m"),
    ],
    "HTML / PHP": [
        (re.compile(r"^(\s*)(?:public|private|protected|static|\s)*function\s+(\w+)"), "ƒ"),
        (re.compile(r"^(\s*)(?:abstract\s+|final\s+)?class\s+(\w+)"), "C"),
        (re.compile(r"""^(\s*)<(?:div|section|form|table|script|style)[^>]*\bid=["']([\w-]+)"""), "#"),
    ],
    "Go": [(re.compile(r"^()func\s+(?:\([^)]*\)\s*)?(\w+)"), "ƒ"), (re.compile(r"^()type\s+(\w+)\s+(?:struct|interface)"), "C")],
    "Rust": [(re.compile(r"^(\s*)(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+(\w+)"), "ƒ"),
             (re.compile(r"^(\s*)(?:pub\s+)?(?:struct|enum|trait|impl)\s+(\w+)"), "C")],
    "Swift": [(re.compile(r"^(\s*)(?:@\w+\s+)*(?:(?:public|private|internal|static|override|open|fileprivate|mutating)\s+)*func\s+(\w+)"), "ƒ"),
              (re.compile(r"^(\s*)(?:(?:public|private|final|open)\s+)*(?:class|struct|enum|protocol|extension)\s+(\w+)"), "C")],
    "Kotlin": [(re.compile(r"^(\s*)(?:\w+\s+)*fun\s+(?:<[^>]*>\s*)?(\w+)"), "ƒ"),
               (re.compile(r"^(\s*)(?:\w+\s+)*(?:class|object|interface)\s+(\w+)"), "C")],
    "Bash / Shell": [(re.compile(r"^(\s*)(?:function\s+)?([\w-]+)\s*\(\)\s*\{?"), "ƒ"),
                     (re.compile(r"^(\s*)function\s+([\w-]+)"), "ƒ")],
    "Batch": [(re.compile(r"^()\:(\w+)"), ":")],
    "SQL": [(re.compile(r"(?i)^(\s*)create\s+(?:or\s+replace\s+)?(?:procedure|function|table|view|trigger)\s+([\w.\[\]`\"]+)"), "ƒ")],
    "Markdown": [(re.compile(r"^()(#{1,6}\s+.+?)\s*#*$"), "H")],
    "Lua": [(re.compile(r"^(\s*)(?:local\s+)?function\s+([\w.:]+)"), "ƒ")],
    "Ruby": [(re.compile(r"^(\s*)def\s+([\w.?!]+)"), "ƒ"), (re.compile(r"^(\s*)(?:class|module)\s+([\w:]+)"), "C")],
    "Perl": [(re.compile(r"^(\s*)sub\s+(\w+)"), "ƒ")],
    "INI / Properties": [(re.compile(r"^()\[([^\]]+)\]"), "§")],
    "YAML": [(re.compile(r"^()([\w.-]+):"), "§")],
    "CSS": [(re.compile(r"^(\s*)([^{};/@][^{};]*?)\s*\{"), "#"), (re.compile(r"^(\s*)(@media[^{]+)\{"), "@")],
    "Pascal": [(re.compile(r"(?i)^(\s*)(?:procedure|function)\s+([\w.]+)"), "ƒ")],
    "TeX / LaTeX": [(re.compile(r"^()\\((?:sub)*section\*?\{[^}]*\})"), "§")],
    "Makefile": [(re.compile(r"^()([\w.%/-]+)\s*:(?!=)"), "◎")],
}
FUNC_PATTERNS["TypeScript"] = FUNC_PATTERNS["JavaScript"] + [
    (re.compile(r"^(\s*)(?:export\s+)?(?:interface|type|enum)\s+(\w+)"), "T")]
C_LIKE = {"C / C++", "C#", "Java"}


def extract_functions(text, language):
    items = []
    if language in C_LIKE:
        cls = re.compile(r"^(\s*)(?:public\s+|private\s+|protected\s+|internal\s+|static\s+|abstract\s+|final\s+|sealed\s+|partial\s+)*(?:class|struct|interface|enum|namespace)\s+(\w+)")
        for ln, line in enumerate(text.splitlines(), 1):
            m = cls.match(line)
            if m:
                items.append((ln, len(m.group(1).expandtabs(4)), m.group(2), "C"))
                continue
            m = _C_LIKE_FUNC.match(line)
            if m and m.group(1) not in _C_KEYWORDS and not line.lstrip().startswith(("//", "*", "#", "return", "else")):
                indent = len(line) - len(line.lstrip())
                items.append((ln, indent, m.group(1), "ƒ"))
        return items
    pats = FUNC_PATTERNS.get(language)
    if not pats:
        return items
    for ln, line in enumerate(text.splitlines(), 1):
        for rx, kind in pats:
            m = rx.match(line)
            if m:
                indent = len(m.group(1).expandtabs(4)) if m.group(1) else 0
                name = m.group(2).strip()
                if language == "Markdown":
                    indent = (len(name) - len(name.lstrip("#")) - 1) * 4
                    name = name.lstrip("#").strip()
                items.append((ln, indent, name, kind))
                break
        if len(items) > 5000:
            break
    return items


class FunctionList(QDockWidget):
    def __init__(self, win):
        super().__init__("Fonksiyon Listesi", win)
        self.setObjectName("FunctionList")
        self.win = win
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.itemActivated.connect(self._goto)
        self.tree.itemClicked.connect(self._goto)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Filtrele…")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        self.sort_btn = QToolButton()
        self.sort_btn.setText("A↓")
        self.sort_btn.setToolTip("Alfabetik sırala")
        self.sort_btn.setCheckable(True)
        self.sort_btn.toggled.connect(lambda _: self.refresh())
        top = QHBoxLayout()
        top.setContentsMargins(2, 2, 2, 2)
        top.addWidget(self.filter, 1)
        top.addWidget(self.sort_btn)
        top.addWidget(_tool_btn("⟳", "Yenile", self.refresh))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(top)
        lay.addWidget(self.tree)
        self.setWidget(w)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(600)
        self.timer.timeout.connect(self.refresh)
        self.visibilityChanged.connect(lambda v: v and self.refresh())

    def schedule(self):
        if self.isVisible():
            self.timer.start()

    def refresh(self):
        if not self.isVisible():
            return
        ed = self.win.current_editor()
        self.tree.clear()
        if ed is None:
            return
        if ed.byte_length() > 10 * 1024 * 1024:
            self.tree.addTopLevelItem(QTreeWidgetItem(["(dosya çok büyük)"]))
            return
        items = extract_functions(ed.text(), ed.language)
        root = QTreeWidgetItem([ed.display_name()])
        f = root.font(0)
        f.setBold(True)
        root.setFont(0, f)
        self.tree.addTopLevelItem(root)
        if self.sort_btn.isChecked():
            items = sorted(items, key=lambda x: x[2].casefold())
            for ln, _, name, kind in items:
                self._add(root, ln, name, kind)
        else:
            stack = [(-1, root)]
            for ln, indent, name, kind in items:
                while len(stack) > 1 and stack[-1][0] >= indent:
                    stack.pop()
                it = self._add(stack[-1][1], ln, name, kind)
                if kind in ("C", "H", "§", "T"):
                    stack.append((indent, it))
        if not items:
            root.addChild(QTreeWidgetItem([f"({ed.language}: öğe bulunamadı)"]))
        self.tree.expandAll()
        self._apply_filter(self.filter.text())

    def _add(self, parent, ln, name, kind):
        it = QTreeWidgetItem([f"{kind}  {name}"])
        it.setData(0, Qt.ItemDataRole.UserRole, ln)
        it.setToolTip(0, f"Satır {ln}")
        colors = {"ƒ": "#2B79D0", "m": "#2B79D0", "C": "#8E5BD0", "T": "#8E5BD0", "H": "#D9534F", "§": "#3FA34D"}
        it.setForeground(0, QColor(colors.get(kind, "#6B7280")))
        parent.addChild(it)
        return it

    def _apply_filter(self, text):
        text = text.casefold()

        def walk(item):
            visible_child = False
            for i in range(item.childCount()):
                visible_child |= walk(item.child(i))
            match = not text or text in item.text(0).casefold()
            item.setHidden(not (match or visible_child) and item.parent() is not None)
            return match or visible_child
        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i))

    def _goto(self, item, _c=0):
        ln = item.data(0, Qt.ItemDataRole.UserRole)
        ed = self.win.current_editor()
        if ln and ed:
            ed.goto_line(int(ln))


# ===================================================================== Belge Haritası
class _MapView(QsciScintilla):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.setReadOnly(True)
        for m in range(5):
            self.setMarginWidth(m, 0)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setCaretWidth(0)
        self.setCaretLineVisible(False)
        self.SendScintilla(SB.SCI_SETCURSOR, 2)  # ok imleci
        self.overlay = QWidget(self.viewport())
        self.overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.overlay.setStyleSheet("background: rgba(43,121,208,0.18); border: 1px solid rgba(43,121,208,0.6);")
        self._dragging = False

    def mousePressEvent(self, e):
        self._dragging = True
        self.panel.jump(e.position().y())

    def mouseMoveEvent(self, e):
        if self._dragging:
            self.panel.jump(e.position().y())

    def mouseReleaseEvent(self, e):
        self._dragging = False

    def wheelEvent(self, e):
        ed = self.panel.source
        if ed is not None:
            ed.wheelEvent(e)

    def keyPressEvent(self, e):
        e.ignore()


class DocumentMap(QDockWidget):
    ZOOM = -10

    def __init__(self, win):
        super().__init__("Belge Haritası", win)
        self.setObjectName("DocumentMap")
        self.win = win
        self.source = None
        self.view = _MapView(self)
        self.setWidget(self.view)
        self.setMinimumWidth(120)
        self.visibilityChanged.connect(lambda v: v and self.attach(self.win.current_editor()))

    def attach(self, ed):
        if self.source is not None:
            try:
                self.source.verticalScrollBar().valueChanged.disconnect(self.sync)
            except (TypeError, RuntimeError):
                pass
        self.source = ed
        if ed is None or not self.isVisible():
            return
        self.view.setDocument(ed.document())
        lx = ed.lexer()
        if lx is not None:
            # aynı lexer sınıfından kopya; renkleri kaynaktan al
            clone = type(lx)(self.view)
            for st in range(128):
                if lx.description(st):
                    clone.setColor(lx.color(st), st)
                    clone.setPaper(lx.paper(st), st)
                    clone.setFont(lx.font(st), st)
            clone.setDefaultPaper(lx.paper(0))
            self.view.setLexer(clone)
        else:
            self.view.setLexer(None)
            self.view.setPaper(ed.paper())
            self.view.setColor(ed.color())
            self.view.setFont(ed.font())
        self.view.zoomTo(self.ZOOM)
        self.view.setWrapMode(ed.wrapMode())
        ed.verticalScrollBar().valueChanged.connect(self.sync)
        QTimer.singleShot(0, self.sync)

    def _line_h(self):
        return max(1, self.view.SendScintilla(SB.SCI_TEXTHEIGHT, 0))

    def sync(self, *_):
        ed = self.source
        if ed is None or not self.isVisible():
            return
        try:
            first = ed.firstVisibleLine()
        except RuntimeError:
            self.source = None
            return
        on_screen = ed.SendScintilla(SB.SCI_LINESONSCREEN)
        total = max(1, ed.SendScintilla(SB.SCI_GETLINECOUNT) if ed.wrapMode() == QsciScintilla.WrapMode.WrapNone
                    else ed.SendScintilla(SB.SCI_VISIBLEFROMDOCLINE, ed.lines()))
        lh = self._line_h()
        map_lines = max(1, self.view.viewport().height() // lh)
        if total > map_lines:
            ratio = first / max(1, total - on_screen) if total > on_screen else 0
            map_first = int(ratio * (total - map_lines))
        else:
            map_first = 0
        self.view.setFirstVisibleLine(map_first)
        y = (first - map_first) * lh
        self.view.overlay.setGeometry(0, y, self.view.viewport().width(), max(6, on_screen * lh))
        self.view.overlay.show()

    def jump(self, y):
        ed = self.source
        if ed is None:
            return
        lh = self._line_h()
        target = self.view.firstVisibleLine() + int(y // lh)
        on_screen = ed.SendScintilla(SB.SCI_LINESONSCREEN)
        ed.setFirstVisibleLine(max(0, target - on_screen // 2))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.sync()


# ===================================================================== Belge Listesi
class DocumentList(QDockWidget):
    def __init__(self, win):
        super().__init__("Belge Listesi", win)
        self.setObjectName("DocumentList")
        self.win = win
        self.list = QListWidget()
        self.list.itemClicked.connect(self._activate)
        self.list.itemActivated.connect(self._activate)
        self.setWidget(self.list)
        self.visibilityChanged.connect(lambda v: v and self.refresh())

    def refresh(self):
        if not self.isVisible():
            return
        self.list.clear()
        cur = self.win.current_editor()
        for ed in self.win.all_editors():
            name = ed.display_name()
            view = self.win.view_index_of(ed)
            it = QListWidgetItem(self.win.tab_icon(ed),
                                 name + ("" if view == 0 else "   [2. görünüm]"))
            it.setToolTip("<span>" + html.escape(ed.file_path or name) + "</span>")
            it.setData(Qt.ItemDataRole.UserRole, id(ed))
            self.list.addItem(it)
            if ed is cur:
                self.list.setCurrentItem(it)

    def _activate(self, item):
        key = item.data(Qt.ItemDataRole.UserRole)
        for ed in self.win.all_editors():
            if id(ed) == key:
                self.win.activate_editor(ed)
                return


# ===================================================================== Çıktı (Çalıştır)
class OutputPanel(QDockWidget):
    def __init__(self, win):
        super().__init__("Çıktı", win)
        self.setObjectName("OutputPanel")
        self.win = win
        self.proc = None
        self.out = QPlainTextEdit()
        self.out.setObjectName("Output")
        self.out.setReadOnly(True)
        f = QFont("Menlo", 12)
        f.setStyleHint(QFont.StyleHint.Monospace)
        self.out.setFont(f)
        self.out.setMaximumBlockCount(20000)
        self.status = QLabel("")
        self.input = QLineEdit()
        self.input.setPlaceholderText("Programa girdi gönder (Enter)…")
        self.input.returnPressed.connect(self._send_input)
        top = QHBoxLayout()
        top.setContentsMargins(4, 2, 4, 2)
        top.addWidget(self.status, 1)
        self.stop_btn = _tool_btn("■ Durdur", "İşlemi durdur", self.stop)
        top.addWidget(self.stop_btn)
        top.addWidget(_tool_btn("Temizle", "Çıktıyı temizle", self.out.clear))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(top)
        lay.addWidget(self.out)
        lay.addWidget(self.input)
        self.setWidget(w)
        self.stop_btn.setEnabled(False)

    @staticmethod
    def env():
        env = QProcessEnvironment.systemEnvironment()
        base = [p for p in env.value("PATH", "").split(":") if p] or ["/usr/bin", "/bin", "/usr/sbin", "/sbin"]
        for p in ("/usr/bin", "/bin", "/usr/sbin", "/sbin"):
            if p not in base:
                base.append(p)
        # Homebrew yolları eklenir ama sistem dizinlerinden sonra; dünya-yazılabilir dizinler atlanır
        for p in ("/opt/homebrew/bin", "/usr/local/bin"):
            if p not in base and os.path.isdir(p) and not (os.stat(p).st_mode & 0o002):
                base.append(p)
        env.insert("PATH", ":".join(base))
        env.insert("PYTHONUNBUFFERED", "1")
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("LANG", env.value("LANG", "tr_TR.UTF-8"))
        return env

    def run(self, command, cwd):
        self.stop()
        self.show()
        self.raise_()
        self._write(f"$ {command}\n", "#2B79D0")
        self.proc = QProcess(self)
        self.proc.setProcessEnvironment(self.env())
        self.proc.setWorkingDirectory(cwd or os.path.expanduser("~"))
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.finished.connect(self._finished)
        self.proc.errorOccurred.connect(lambda err: self._write(f"[hata] {err}\n", "#D9534F"))
        self.status.setText("Çalışıyor…")
        self.stop_btn.setEnabled(True)
        self.proc.start("/bin/zsh" if os.path.exists("/bin/zsh") else "/bin/sh", ["-lc", command])

    def _read(self):
        data = bytes(self.proc.readAllStandardOutput())
        self._write(data.decode("utf-8", errors="replace"))

    def _write(self, text, color=None):
        try:
            cur = self.out.textCursor()
        except RuntimeError:
            return
        cur.movePosition(QTextCursor.MoveOperation.End)
        if color:
            fmt = cur.charFormat()
            fmt.setForeground(QColor(color))
            cur.insertText(text, fmt)
            fmt.setForeground(self.out.palette().text().color())
            cur.setCharFormat(fmt)
        else:
            cur.insertText(text)
        self.out.setTextCursor(cur)
        self.out.ensureCursorVisible()

    def _send_input(self):
        if self.proc is not None and self.proc.state() == QProcess.ProcessState.Running:
            txt = self.input.text() + "\n"
            self.proc.write(txt.encode("utf-8"))
            self._write(txt, "#3FA34D")
            self.input.clear()

    def _finished(self, code, _status):
        self._write(f"\n[Süreç {code} koduyla bitti]\n\n", "#6B7280")
        self.status.setText(f"Bitti (çıkış kodu {code})")
        self.stop_btn.setEnabled(False)

    def stop(self):
        if self.proc is not None and self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(2000)
