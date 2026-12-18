"""Ana pencere: iki görünüm, sekmeler, araç çubuğu, menüler, paneller, oturum."""
import datetime
import html
import json
import os
import shutil
import subprocess
import sys
import urllib.parse

from PyQt6.QtCore import Qt, QTimer, QFileSystemWatcher, QEvent, QByteArray, QSize
from PyQt6.QtGui import QAction, QActionGroup, QKeySequence, QGuiApplication
from PyQt6.QtWidgets import (
    QMainWindow, QTabWidget, QLabel, QFileDialog, QMessageBox, QInputDialog, QApplication,
    QToolButton, QMenu, QSplitter, QWidget, QVBoxLayout, QToolBar, QDockWidget,
)
from PyQt6.Qsci import QsciMacro, QsciScintillaBase as SB

from . import msgbox
from . import APP_NAME, APP_VERSION, languages, themes, tools, icons, style
from .config import Config, data_dir
from .dialogs import FindDialog, FindBar
from .editor import Editor
from .panels import FolderWorkspace, FunctionList, DocumentMap, DocumentList, OutputPanel
from .plugins import load_plugins, plugins_dir
from .results import ResultsPanel
from .textio import (ENCODINGS, EOL_LABELS, EOL_LF, EOL_CRLF, EOL_CR,
                     read_file, write_file, can_encode)

FILE_FILTERS = ("Tüm dosyalar (*);;Metin (*.txt *.log *.md);;Python (*.py);;"
                "Web (*.html *.htm *.css *.js *.ts *.php *.json);;"
                "C / C++ (*.c *.h *.cpp *.hpp);;Betikler (*.sh *.bat *.cmd *.ps1)")
SCI_MULTIPLESELECTADDNEXT = getattr(SB, "SCI_MULTIPLESELECTADDNEXT", 2688)
SCI_MULTIPLESELECTADDEACH = getattr(SB, "SCI_MULTIPLESELECTADDEACH", 2689)
SCI_TARGETWHOLEDOCUMENT = getattr(SB, "SCI_TARGETWHOLEDOCUMENT", 2690)


class View(QTabWidget):
    """Bir düzenleme görünümü (Notepad++'taki ana / ikincil görünüm)."""

    def __init__(self, win, index):
        super().__init__()
        self.win = win
        self.index = index
        self.setObjectName("EditorView")
        self.setDocumentMode(True)
        self.setTabsClosable(True)
        self.setMovable(True)
        self.setElideMode(Qt.TextElideMode.ElideMiddle)
        self.setUsesScrollButtons(True)
        self.setIconSize(QSize(16, 16))
        self.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabBar().customContextMenuRequested.connect(self._context_menu)
        self.tabBar().installEventFilter(self)
        self.installEventFilter(self)
        self.tabCloseRequested.connect(lambda i: win.close_editor(self.widget(i)))
        self.currentChanged.connect(lambda _i: win._on_view_tab_changed(self))
        self.tabBar().tabBarClicked.connect(lambda _i: win.set_active_view(self))

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.Type.MouseButtonDblClick, QEvent.Type.MouseButtonRelease) \
                and obj in (self.tabBar(), self):
            pos = ev.position().toPoint()
            if obj is self:
                pos = self.tabBar().mapFrom(self, pos)
            idx = self.tabBar().tabAt(pos)
            if t == QEvent.Type.MouseButtonRelease and ev.button() == Qt.MouseButton.MiddleButton and idx >= 0:
                self.win.close_editor(self.widget(idx))
                return True
            if t == QEvent.Type.MouseButtonDblClick:
                if idx < 0:
                    self.win.set_active_view(self)
                    self.win.new_tab()
                    return True
                if self.win.cfg.get("dbl_click_close_tab"):
                    self.win.close_editor(self.widget(idx))
                    return True
        return super().eventFilter(obj, ev)

    def _context_menu(self, pos):
        idx = self.tabBar().tabAt(pos)
        if idx < 0:
            return
        ed = self.widget(idx)
        w = self.win
        m = QMenu(self)
        m.addAction("Kapat", lambda: w.close_editor(ed))
        m.addAction("Bunun Dışındakileri Kapat", lambda: w.close_others(ed))
        m.addAction("Soldakileri Kapat", lambda: w.close_side(ed, left=True))
        m.addAction("Sağdakileri Kapat", lambda: w.close_side(ed, left=False))
        m.addAction("Kaydedilmemişler Hariç Tümünü Kapat", w.close_unchanged)
        m.addSeparator()
        m.addAction("Kaydet", lambda: w.save(ed))
        m.addAction("Farklı Kaydet…", lambda: w.save_as(ed))
        m.addAction("Yeniden Adlandır…", lambda: w.rename_editor(ed))
        m.addAction("Diskten Yeniden Yükle", lambda: w.reload_editor(ed))
        m.addSeparator()
        pin = m.addAction("Sekmeyi Sabitle", lambda: w.toggle_pin(ed))
        pin.setCheckable(True)
        pin.setChecked(ed.pinned)
        ro = m.addAction("Salt Okunur", lambda: w.toggle_readonly(ed))
        ro.setCheckable(True)
        ro.setChecked(ed.isReadOnly())
        m.addSeparator()
        m.addAction("Diğer Görünüme Taşı", lambda: w.move_to_other_view(ed))
        m.addAction("Diğer Görünüme Klonla", lambda: w.clone_to_other_view(ed))
        m.addSeparator()
        has = bool(ed.file_path)
        for text, fn in (("Tam Dosya Yolunu Kopyala", lambda: QApplication.clipboard().setText(ed.file_path)),
                         ("Dosya Adını Kopyala", lambda: QApplication.clipboard().setText(os.path.basename(ed.file_path))),
                         ("Finder'da Göster", lambda: w.reveal_in_finder(ed)),
                         ("Terminal'de Aç", lambda: w.open_terminal(ed))):
            a = m.addAction(text, fn)
            a.setEnabled(has)
        m.exec(self.tabBar().mapToGlobal(pos))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = Config()
        if not self.cfg.get("theme"):
            try:
                dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
            except AttributeError:
                dark = False
            self.cfg.set("theme", themes.DEFAULT_DARK_THEME if dark else themes.DEFAULT_THEME)
        self.zoom = 0
        self.last_dir = os.path.expanduser("~")
        self._prompting = set()
        self._find_dialog = None
        self._syncing = False
        self._sync_offset = (0, 0)
        self.registry = {}
        self.default_shortcuts = {}
        self.macro_rec = None
        self.current_macro = ""
        self.plugin_menus = []
        self.action_icons = {}
        self.column_mode = False
        self.chrome = style.chrome_palette(themes.theme(self.cfg.get("theme")))

        self.setWindowTitle(APP_NAME)
        self.resize(1200, 800)
        self.setAcceptDrops(True)
        self.setUnifiedTitleAndToolBarOnMac(False)
        self.setDockNestingEnabled(True)

        # Görünümler
        self.views = [View(self, 0), View(self, 1)]
        self.active_view = self.views[0]
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        for v in self.views:
            self.splitter.addWidget(v)
        self.views[1].hide()
        plus = QToolButton()
        plus.setText("+")
        plus.setObjectName("NewTabButton")
        plus.setToolTip("Yeni sekme (⌘N)")
        plus.setAutoRaise(True)
        plus.clicked.connect(lambda: (self.set_active_view(self.views[0]), self.new_tab()))
        self.views[0].setCornerWidget(plus, Qt.Corner.TopRightCorner)

        self.find_bar = FindBar(self)
        central = QWidget()
        cl = QVBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(self.splitter, 1)
        cl.addWidget(self.find_bar)
        self.setCentralWidget(central)

        # Paneller
        self.results_panel = ResultsPanel(self)
        self.output_panel = OutputPanel(self)
        self.folder_panel = FolderWorkspace(self)
        self.func_panel = FunctionList(self)
        self.map_panel = DocumentMap(self)
        self.doclist_panel = DocumentList(self)
        A = Qt.DockWidgetArea
        self.addDockWidget(A.BottomDockWidgetArea, self.results_panel)
        self.addDockWidget(A.BottomDockWidgetArea, self.output_panel)
        self.tabifyDockWidget(self.results_panel, self.output_panel)
        self.addDockWidget(A.LeftDockWidgetArea, self.folder_panel)
        self.addDockWidget(A.LeftDockWidgetArea, self.doclist_panel)
        self.addDockWidget(A.RightDockWidgetArea, self.func_panel)
        self.addDockWidget(A.RightDockWidgetArea, self.map_panel)
        for d in (self.results_panel, self.output_panel, self.folder_panel, self.func_panel,
                  self.map_panel, self.doclist_panel):
            d.hide()

        self.watcher = QFileSystemWatcher(self)
        self.watcher.fileChanged.connect(self._on_file_changed)

        self._build_status_bar()
        self._build_menus()
        self._build_toolbar()
        self._apply_shortcut_overrides()
        self._load_plugins()

        self._session_timer = QTimer(self)
        self._session_timer.timeout.connect(self._autosave_session)
        self._session_timer.start(max(5, self.cfg.get("autosave_secs")) * 1000)

        geo = self.cfg._s.value("geometry")
        if isinstance(geo, QByteArray):
            self.restoreGeometry(geo)
        state = self.cfg._s.value("window_state")
        if isinstance(state, QByteArray):
            self.restoreState(state)
        if self.cfg.get("always_on_top"):
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.apply_app_style()
        QApplication.instance().focusChanged.connect(self._on_focus_changed)

    # ================================================================ yardımcılar
    @property
    def tabs(self):
        return self.active_view

    def current_editor(self):
        w = self.active_view.currentWidget()
        if isinstance(w, Editor):
            return w
        w = self.views[0].currentWidget()
        return w if isinstance(w, Editor) else None

    def all_editors(self):
        out = []
        for v in self.views:
            out.extend(v.widget(i) for i in range(v.count()))
        return out

    def view_of(self, ed):
        for v in self.views:
            if v.indexOf(ed) >= 0:
                return v
        return None

    def view_index_of(self, ed):
        v = self.view_of(ed)
        return v.index if v else -1

    def index_of(self, ed):
        v = self.view_of(ed)
        return v.indexOf(ed) if v else -1

    def activate_editor(self, ed):
        v = self.view_of(ed)
        if v is None:
            return
        self.set_active_view(v)
        v.setCurrentWidget(ed)
        ed.setFocus()

    def set_active_view(self, view):
        if self.active_view is not view:
            self.active_view = view
            self._on_current_changed()

    def _on_focus_changed(self, _old, new):
        if isinstance(new, Editor):
            v = self.view_of(new)
            if v is not None and v is not self.active_view:
                self.active_view = v
                self._on_current_changed()

    def _on_view_tab_changed(self, view):
        if view is self.active_view:
            self._on_current_changed()
        if view.count() == 0:
            return

    def _on_current_changed(self):
        self._update_window_title()
        self.update_status()
        ed = self.current_editor()
        self.func_panel.schedule()
        self.map_panel.attach(ed)
        self.doclist_panel.refresh()
        if ed is not None:
            self.act_readonly.setChecked(ed.isReadOnly())
            self.act_monitor.setChecked(ed.monitoring)
            if self.find_bar.isVisible() and self.find_bar.edit.text():
                self.find_bar._search(self.find_bar.edit.text())

    def doc_ptr(self, ed):
        return ed.SendScintilla(SB.SCI_GETDOCPOINTER)

    def siblings(self, ed):
        ptr = self.doc_ptr(ed)
        return [e for e in self.all_editors() if e is not ed and self.doc_ptr(e) == ptr]

    def editor_for_path(self, path):
        norm = os.path.realpath(path)
        for ed in self.all_editors():
            if ed.file_path and os.path.realpath(ed.file_path) == norm:
                return ed
        return None

    def disk_icon_name(self, ed):
        if ed.isReadOnly():
            return "disk_readonly"
        return "disk_modified" if ed.isModified() else "disk_saved"

    # ================================================================ arayüz: durum çubuğu
    def _build_status_bar(self):
        sb = self.statusBar()
        self.lbl_type = QLabel()
        sb.addWidget(self.lbl_type, 1)
        sb.messageChanged.connect(lambda msg: self.lbl_type.setVisible(not msg))

        def btn(tip):
            b = QToolButton()
            b.setAutoRaise(True)
            b.setToolTip(tip)
            b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            b.setStyleSheet("QToolButton { padding: 0 8px; } QToolButton::menu-indicator { image: none; }")
            return b
        self.lbl_len = QLabel()
        self.lbl_pos = QLabel()
        self.btn_eol = btn("Satır sonu biçimi")
        self.btn_enc = btn("Kodlama")
        self.btn_ins = btn("Ekleme / Üzerine yazma (tıkla)")
        self.btn_ins.setPopupMode(QToolButton.ToolButtonPopupMode.DelayedPopup)
        self.btn_ins.clicked.connect(lambda: self.current_editor() and self.current_editor().toggle_overtype())
        for w in (self.lbl_len, self.lbl_pos):
            w.setContentsMargins(10, 0, 10, 0)
            sb.addPermanentWidget(w)
        for w in (self.btn_eol, self.btn_enc, self.btn_ins):
            sb.addPermanentWidget(w)

    def apply_app_style(self):
        t = themes.theme(self.cfg.get("theme"))
        self.chrome = style.apply(QApplication.instance(), t, self.cfg.get("ui_style"),
                                  self.cfg.get("accent_statusbar"))
        self.refresh_icons()
        self._apply_chrome_settings()

    def _icon(self, name):
        st = self.cfg.get("icon_style")
        if self.cfg.get("ui_style") != "Modern" and st == "Modern":
            c, a = ("#D0D4DA", "#5AA0FF") if QApplication.palette().window().color().lightness() < 128 \
                else ("#4A5160", "#0969DA")
        else:
            c = style.mix(self.chrome["text"], self.chrome["window"], 0.25)
            a = self.chrome["accent"]
        return icons.icon(name, style=st, c=c, a=a)

    def tab_icon(self, ed):
        return self._icon(self.disk_icon_name(ed))

    def refresh_icons(self):
        for a, name in self.action_icons.items():
            a.setIcon(self._icon(name))
        for ed in self.all_editors():
            self._update_tab_title(ed)

    def _apply_chrome_settings(self):
        self.toolbar.setVisible(self.cfg.get("toolbar"))
        s = 24 if self.cfg.get("toolbar_big") else 18
        self.toolbar.setIconSize(QSize(s, s))
        self.statusBar().setVisible(self.cfg.get("statusbar"))

    # ================================================================ arayüz: menüler
    def _act(self, menu, text, slot=None, shortcut=None, checkable=False, checked=False,
             role=None, icon=None, tip=None):
        a = QAction(text, self)
        seqs = []
        if shortcut:
            seqs = shortcut if isinstance(shortcut, (list, tuple)) else [shortcut]
            a.setShortcuts([QKeySequence(s) for s in seqs])
        if checkable:
            a.setCheckable(True)
            a.setChecked(checked)
        if slot:
            if checkable:
                a.toggled.connect(slot)
            else:
                a.triggered.connect(lambda _=False, s=slot: s())
        if role is not None:
            a.setMenuRole(role)
        if icon:
            self.action_icons[a] = icon
        if tip:
            a.setToolTip(tip)
        a.setIconVisibleInMenu(False)
        menu.addAction(a)
        key = f"{menu.title().replace('&', '')}/{text}"
        self.registry[key] = a
        self.default_shortcuts[key] = [QKeySequence(s).toString(QKeySequence.SequenceFormat.PortableText)
                                       for s in seqs]
        return a

    def _ed(self, name, *args):
        def f():
            ed = self.current_editor()
            if ed is not None:
                getattr(ed, name)(*args)
        return f

    def _build_menus(self):
        mb = self.menuBar()
        R = QAction.MenuRole

        # ------------------------------------------------ Dosya
        m = mb.addMenu("Dosya")
        self.act_new = self._act(m, "Yeni", lambda: self.new_tab(), "Ctrl+N", icon="new")
        self.act_open = self._act(m, "Aç…", self.open_dialog, "Ctrl+O", icon="open")
        sub = m.addMenu("Kapsayan Klasörde Aç")
        self._act(sub, "Finder", lambda: self.reveal_in_finder(self.current_editor()))
        self._act(sub, "Terminal", lambda: self.open_terminal(self.current_editor()))
        self._act(m, "Klasörü Çalışma Alanı Olarak Aç…", self.folder_panel.add_folder)
        self.recent_menu = m.addMenu("Son Açılan Dosyalar")
        self.recent_menu.aboutToShow.connect(self._fill_recent_menu)
        self._act(m, "Diskten Yeniden Yükle", lambda: self.reload_editor(self.current_editor()))
        m.addSeparator()
        self.act_save = self._act(m, "Kaydet", lambda: self.save(), "Ctrl+S", icon="save")
        self._act(m, "Farklı Kaydet…", lambda: self.save_as(), "Ctrl+Shift+S")
        self._act(m, "Kopyasını Kaydet…", self.save_copy)
        self.act_save_all = self._act(m, "Tümünü Kaydet", self.save_all, "Ctrl+Alt+S", icon="save_all")
        self._act(m, "Yeniden Adlandır…", lambda: self.rename_editor(self.current_editor()))
        m.addSeparator()
        self.act_close = self._act(m, "Kapat", lambda: self.close_editor(self.current_editor()), "Ctrl+W", icon="close")
        self.act_close_all = self._act(m, "Tümünü Kapat", self.close_all, "Ctrl+Shift+W", icon="close_all")
        sub = m.addMenu("Birden Çok Belgeyi Kapat")
        self._act(sub, "Bunun Dışındakileri Kapat", lambda: self.close_others(self.current_editor()))
        self._act(sub, "Soldakileri Kapat", lambda: self.close_side(self.current_editor(), True))
        self._act(sub, "Sağdakileri Kapat", lambda: self.close_side(self.current_editor(), False))
        self._act(sub, "Değiştirilmemişleri Kapat", self.close_unchanged)
        self._act(m, "Çöp Kutusuna Taşı (Diskten Sil)", self.trash_current)
        m.addSeparator()
        self._act(m, "Oturum Yükle…", self.load_session_file)
        self._act(m, "Oturumu Kaydet…", self.save_session_file)
        m.addSeparator()
        self.act_print = self._act(m, "Yazdır…", self.print_current, "Ctrl+P", icon="print")
        m.addSeparator()
        self._act(m, "Çıkış", self.close, "Ctrl+Q", role=R.QuitRole)

        # ------------------------------------------------ Düzen
        m = mb.addMenu("Düzen")
        self.act_undo = self._act(m, "Geri Al", self._ed("undo"), "Ctrl+Z", icon="undo")
        self.act_redo = self._act(m, "Yinele", self._ed("redo"), ["Ctrl+Shift+Z", "Ctrl+Y"], icon="redo")
        m.addSeparator()
        self.act_cut = self._act(m, "Kes", self._ed("cut"), "Ctrl+X", icon="cut")
        self.act_copy = self._act(m, "Kopyala", self._ed("copy"), "Ctrl+C", icon="copy")
        self.act_paste = self._act(m, "Yapıştır", self._ed("paste"), "Ctrl+V", icon="paste")
        self._act(m, "Sil", self._ed("removeSelectedText"))
        self._act(m, "Tümünü Seç", self._ed("selectAll"), "Ctrl+A")
        sub = m.addMenu("Çoklu Seçim")
        self._act(sub, "Sonraki Eşleşmeyi Seçime Ekle", lambda: self._multi_select(False), "Ctrl+Shift+D")
        self._act(sub, "Tüm Eşleşmeleri Seç", lambda: self._multi_select(True), "Ctrl+Shift+Alt+D")
        sub = m.addMenu("Panoya Kopyala")
        self._act(sub, "Tam Dosya Yolu", lambda: self.copy_path("full"))
        self._act(sub, "Dosya Adı", lambda: self.copy_path("name"))
        self._act(sub, "Klasör Yolu", lambda: self.copy_path("dir"))
        sub = m.addMenu("Girinti")
        self._act(sub, "Girintiyi Artır", self._indent(True), "Ctrl+]")
        self._act(sub, "Girintiyi Azalt", self._indent(False), "Ctrl+[")
        sub = m.addMenu("Harf Dönüşümü")
        self._act(sub, "BÜYÜK HARF", self._ed("change_case", "upper"), "Ctrl+Shift+U")
        self._act(sub, "küçük harf", self._ed("change_case", "lower"), "Ctrl+U")
        self._act(sub, "Her Kelimenin Baş Harfi Büyük", self._ed("change_case", "title"))
        self._act(sub, "Cümle düzeni", self._ed("change_case", "sentence"))
        self._act(sub, "tERS dÜZEN", self._ed("change_case", "swap"))
        sub = m.addMenu("Satır İşlemleri")
        self._act(sub, "Geçerli Satırı Çoğalt", self._ed("duplicate_line"), "Ctrl+D")
        self._act(sub, "Satırı Sil", self._ed("delete_line"), "Ctrl+Shift+L")
        self._act(sub, "Satırı Yukarı Taşı", self._ed("move_lines", True), "Meta+Shift+Up")
        self._act(sub, "Satırı Aşağı Taşı", self._ed("move_lines", False), "Meta+Shift+Down")
        self._act(sub, "Satırları Birleştir", self._ed("join_lines"), "Ctrl+J")
        self._act(sub, "Satırları Böl (kenar sütununa göre)", self._ed("split_lines"))
        self._act(sub, "Üste Boş Satır Ekle", self._insert_blank(True), "Ctrl+Alt+Return")
        self._act(sub, "Alta Boş Satır Ekle", self._insert_blank(False), "Ctrl+Shift+Alt+Return")
        sub.addSeparator()
        self._act(sub, "Sırala: A → Z", self._ed("sort_lines", False))
        self._act(sub, "Sırala: Z → A", self._ed("sort_lines", True))
        self._act(sub, "Sırala: Sayısal Artan", self._ed("sort_lines", False, "numeric"))
        self._act(sub, "Sırala: Sayısal Azalan", self._ed("sort_lines", True, "numeric"))
        self._act(sub, "Sırala: Uzunluğa Göre", self._ed("sort_lines", False, "length"))
        self._act(sub, "Satırları Ters Çevir", self._ed("reverse_lines"))
        self._act(sub, "Satırları Karıştır", self._ed("shuffle_lines"))
        sub.addSeparator()
        self._act(sub, "Yinelenen Satırları Kaldır", self._ed("remove_duplicate_lines"))
        self._act(sub, "Boş Satırları Kaldır", self._ed("remove_empty_lines", True))
        sub = m.addMenu("Yorum / Açıklama")
        self._act(sub, "Satır Yorumu Aç / Kapa", self._ed("toggle_comment"), "Ctrl+/")
        self._act(sub, "Blok Yorumu Aç / Kapa", self._ed("toggle_comment", True), "Ctrl+Shift+/")
        sub = m.addMenu("Boşluk İşlemleri")
        self._act(sub, "Sondaki Boşlukları Kırp", self._ed("trim_trailing"), "Ctrl+Alt+T")
        self._act(sub, "Baştaki Boşlukları Kırp", self._ed("trim_leading"))
        self._act(sub, "Baştaki ve Sondaki Boşlukları Kırp", lambda: (self._ed("trim_trailing")(), self._ed("trim_leading")()))
        self._act(sub, "Satır Sonlarını Boşluğa Çevir", self._ed("eol_to_space"))
        sub.addSeparator()
        self._act(sub, "Sekmeleri Boşluğa Çevir", self._ed("tabs_to_spaces"))
        self._act(sub, "Baştaki Boşlukları Sekmeye Çevir", self._ed("leading_spaces_to_tabs"))
        sub = m.addMenu("Tarih / Saat Ekle")
        self._act(sub, "Kısa (gg.aa.yyyy ss:dd)", lambda: self.insert_text(datetime.datetime.now().strftime("%d.%m.%Y %H:%M")))
        self._act(sub, "Uzun", lambda: self.insert_text(self._long_date()))
        self._act(sub, "ISO 8601", lambda: self.insert_text(datetime.datetime.now().isoformat(timespec="seconds")))
        sub = m.addMenu("Dikey (Sütun) Seçim")
        self.act_column = self._act(sub, "Sütun Seçim Modu", self.set_column_mode, "Alt+Shift+B", True,
                                    icon="column")
        sub.addSeparator()
        for text, cmd, sc in (("Seçimi Aşağı Genişlet", "down", "Alt+Shift+Down"),
                              ("Seçimi Yukarı Genişlet", "up", "Alt+Shift+Up"),
                              ("Seçimi Sola Genişlet", "left", "Alt+Shift+Left"),
                              ("Seçimi Sağa Genişlet", "right", "Alt+Shift+Right"),
                              ("Satır Başına Genişlet", "home", "Alt+Shift+Home"),
                              ("Satır Sonuna Genişlet", "end", "Alt+Shift+End"),
                              ("Sayfa Yukarı Genişlet", "pageup", "Alt+Shift+PgUp"),
                              ("Sayfa Aşağı Genişlet", "pagedown", "Alt+Shift+PgDown")):
            self._act(sub, text, self._ed("rect_command", cmd), sc)
        sub.addSeparator()
        self._act(sub, "Seçili Satırların Sonuna İmleç Koy", self.cursors_at_line_ends, "Alt+Shift+I")
        self._act(m, "Sütun Düzenleyici…", self.column_editor, "Alt+C")
        self._act(m, "Otomatik Tamamla", self._ed("autoCompleteFromDocument"), "Meta+Space")
        m.addSeparator()
        self.act_readonly = self._act(m, "Salt Okunur", lambda on: self.toggle_readonly(self.current_editor(), on),
                                      None, True)

        # ------------------------------------------------ Ara
        m = mb.addMenu("Ara")
        self.act_find = self._act(m, "Bul…", lambda: self.find_dialog().open_tab(FindDialog.TAB_FIND), "Ctrl+F", icon="find")
        self._act(m, "Dosyalarda Bul…", lambda: self.find_dialog().open_tab(FindDialog.TAB_FIF), "Ctrl+Shift+F")
        self._act(m, "Sonrakini Bul", lambda: self.find_again(True), ["Ctrl+G", "F3"])
        self._act(m, "Öncekini Bul", lambda: self.find_again(False), ["Ctrl+Shift+G", "Shift+F3"])
        self._act(m, "Seçileni Bul (Sonraki)", lambda: self.find_selected(True), "Ctrl+F3")
        self._act(m, "Seçileni Bul (Önceki)", lambda: self.find_selected(False), "Ctrl+Shift+F3")
        self._act(m, "Seçimi Aramada Kullan", self.use_selection_for_find, "Ctrl+E")
        self.act_replace = self._act(m, "Değiştir…", lambda: self.find_dialog().open_tab(FindDialog.TAB_REPLACE), "Ctrl+Alt+F", icon="replace")
        self._act(m, "Artımlı Arama", self.find_bar.open_bar, "Ctrl+Alt+I")
        self._act(m, "Arama Sonuçları Penceresi", self.toggle_results, "Ctrl+Shift+R")
        m.addSeparator()
        self._act(m, "Satıra Git…", self.goto_line_dialog, "Ctrl+L")
        self._act(m, "Eşleşen Paranteze Git", self._ed("moveToMatchingBrace"), "Ctrl+B")
        self._act(m, "Eşleşen Parantezler Arasını Seç", self._ed("selectToMatchingBrace"), "Ctrl+Alt+B")
        m.addSeparator()
        sub = m.addMenu("İşaretle")
        self._act(sub, "Tümünü İşaretle…", lambda: self.find_dialog().open_tab(FindDialog.TAB_FIND))
        self._act(sub, "Tüm İşaretleri Temizle", self._ed("clear_marks"))
        sub = m.addMenu("Yer İmi")
        self._act(sub, "Yer İmi Koy / Kaldır", self._ed("toggle_bookmark"), ["Ctrl+F2", "Ctrl+Alt+K"])
        self._act(sub, "Sonraki Yer İmi", lambda: self._bookmark_nav(True), ["F2", "Ctrl+Alt+Down"])
        self._act(sub, "Önceki Yer İmi", lambda: self._bookmark_nav(False), ["Shift+F2", "Ctrl+Alt+Up"])
        self._act(sub, "Tüm Yer İmlerini Temizle", self._ed("clear_bookmarks"))
        sub.addSeparator()
        self._act(sub, "İmli Satırları Kes", self._bookmark_cut)
        self._act(sub, "İmli Satırları Kopyala", lambda: self._bookmark_copy())
        self._act(sub, "İmli Satırları Sil", self._ed("remove_lines", False))
        self._act(sub, "İmsiz Satırları Sil", self._ed("remove_lines", True))
        self._act(sub, "Yer İmlerini Tersine Çevir", self._ed("inverse_bookmarks"))

        # ------------------------------------------------ Görünüm
        m = mb.addMenu("Görünüm")
        self._act(m, "Her Zaman Üstte", self._toggle_on_top, None, True, self.cfg.get("always_on_top"))
        self._act(m, "Tam Ekran", self._toggle_fullscreen, "Ctrl+Meta+F")
        self._act(m, "Dikkat Dağıtmayan Mod", self._toggle_distraction_free, "Ctrl+Shift+Alt+F")
        m.addSeparator()
        sub = m.addMenu("Sembolleri Göster")
        self.act_ws = self._act(sub, "Boşluk ve Sekmeleri Göster", lambda on: self._toggle_cfg("show_ws", on), None, True, self.cfg.get("show_ws"))
        self.act_eol = self._act(sub, "Satır Sonlarını Göster", lambda on: self._toggle_cfg("show_eol", on), None, True, self.cfg.get("show_eol"))
        self.act_all_chars = self._act(sub, "Tüm Karakterleri Göster", self._toggle_all_chars, "Ctrl+Shift+8", True,
                                       self.cfg.get("show_ws") and self.cfg.get("show_eol"), icon="all_chars")
        self.act_guides = self._act(sub, "Girinti Kılavuzunu Göster", lambda on: self._toggle_cfg("indent_guides", on), None, True,
                                    self.cfg.get("indent_guides"), icon="indent_guide")
        sub = m.addMenu("Yakınlaştır")
        self.act_zoom_in = self._act(sub, "Yakınlaştır", lambda: self.set_zoom(self.zoom + 1), ["Ctrl++", "Ctrl+="], icon="zoom_in")
        self.act_zoom_out = self._act(sub, "Uzaklaştır", lambda: self.set_zoom(self.zoom - 1), "Ctrl+-", icon="zoom_out")
        self._act(sub, "Varsayılana Dön", lambda: self.set_zoom(0), "Ctrl+0")
        self.act_wrap = self._act(m, "Satır Kaydırma", lambda on: self._toggle_cfg("wrap", on), "Alt+Z", True,
                                  self.cfg.get("wrap"), icon="wrap")
        m.addSeparator()
        sub = m.addMenu("Katla / Aç")
        self._act(sub, "Tümünü Katla / Aç", self._ed("foldAll", False), "Ctrl+Alt+0")
        self._act(sub, "Tümünü Katla / Aç (Alt Düzeyler Dahil)", self._ed("foldAll", True))
        self._act(sub, "Geçerli Bloğu Katla / Aç", self._fold_current, "Ctrl+Alt+[")
        m.addSeparator()
        self._act(m, "Diğer Görünüme Taşı", lambda: self.move_to_other_view(self.current_editor()))
        self._act(m, "Diğer Görünüme Klonla", lambda: self.clone_to_other_view(self.current_editor()))
        self._act(m, "Görünümler Arası Geçiş", self._switch_view, "Ctrl+Alt+Tab")
        self.act_split_vertical = self._act(m, "Görünümleri Alt Alta Diz", self._toggle_split_orientation, None, True)
        self.act_sync = self._act(m, "Senkron Dikey Kaydırma", self._toggle_sync_v, None, True, icon="sync")
        self.act_sync_h = self._act(m, "Senkron Yatay Kaydırma", self._toggle_sync_h, None, True)
        m.addSeparator()
        for dock, ic, sc in ((self.map_panel, "doc_map", None), (self.func_panel, "func_list", "Ctrl+Shift+Alt+L"),
                             (self.folder_panel, "folder_ws", "Ctrl+Shift+Alt+E"), (self.doclist_panel, "doc_list", None),
                             (self.results_panel, None, None), (self.output_panel, "run", None)):
            a = dock.toggleViewAction()
            if ic:
                self.action_icons[a] = ic
            a.setIconVisibleInMenu(False)
            if sc:
                a.setShortcut(QKeySequence(sc))
            m.addAction(a)
            key = f"Görünüm/{a.text()}"
            self.registry[key] = a
            self.default_shortcuts[key] = [sc] if sc else []
        m.addSeparator()
        self.act_monitor = self._act(m, "Belgeyi İzle (tail -f)", self._toggle_monitor, None, True, icon="monitor")
        self._act(m, "Belge Özeti…", self.document_summary)
        m.addSeparator()
        self._act(m, "Sonraki Sekme", lambda: self._cycle_tab(1), ["Ctrl+Shift+]", "Meta+Tab", "Ctrl+Alt+Right"])
        self._act(m, "Önceki Sekme", lambda: self._cycle_tab(-1), ["Ctrl+Shift+[", "Meta+Shift+Tab", "Ctrl+Alt+Left"])
        for i in range(1, 10):
            a = QAction(self)
            a.setShortcut(QKeySequence(f"Ctrl+{i}"))
            a.triggered.connect(lambda _=False, n=i: self.tabs.setCurrentIndex(
                self.tabs.count() - 1 if n == 9 else n - 1))
            self.addAction(a)

        # ------------------------------------------------ Kodlama
        m = mb.addMenu("Kodlama")
        self.enc_menu = m
        self.enc_group = QActionGroup(self)
        self.enc_actions = {}
        for name in ENCODINGS:
            a = self._act(m, name, None, None, True)
            a.triggered.connect(lambda _=False, n=name: self.convert_encoding(n))
            self.enc_group.addAction(a)
            self.enc_actions[name] = a
        m.addSeparator()
        sub = m.addMenu("Bu Kodlamayla Yeniden Yorumla")
        for name in ENCODINGS:
            self._act(sub, name, lambda n=name: self.reload_with_encoding(n))
        m.addSeparator()
        self.eol_menu = m.addMenu("Satır Sonu Dönüştür")
        self.eol_group = QActionGroup(self)
        self.eol_actions = {}
        for key in (EOL_CRLF, EOL_LF, EOL_CR):
            a = self._act(self.eol_menu, EOL_LABELS[key], None, None, True)
            a.triggered.connect(lambda _=False, k=key: self.convert_eol(k))
            self.eol_group.addAction(a)
            self.eol_actions[key] = a
        self.btn_eol.setMenu(self.eol_menu)
        enc_popup = QMenu(self)
        for name in ENCODINGS:
            enc_popup.addAction(self.enc_actions[name])
        self.btn_enc.setMenu(enc_popup)

        # ------------------------------------------------ Diller
        m = mb.addMenu("Diller")
        self.lang_group = QActionGroup(self)
        self.lang_actions = {}
        self._act(m, "Dili Otomatik Algıla", self.detect_language)
        m.addSeparator()
        names = [languages.PLAIN] + sorted(n for n in languages.LANGUAGES if n != languages.PLAIN)
        groups = {}
        for name in names[1:]:
            groups.setdefault(name[0].upper(), []).append(name)
        a = self._act(m, languages.PLAIN, None, None, True)
        a.triggered.connect(lambda _=False: self.set_language(languages.PLAIN))
        self.lang_group.addAction(a)
        self.lang_actions[languages.PLAIN] = a
        m.addSeparator()
        for letter in sorted(groups):
            target = m if len(groups[letter]) == 1 else m.addMenu(letter)
            for name in groups[letter]:
                a = self._act(target, name, None, None, True)
                a.triggered.connect(lambda _=False, n=name: self.set_language(n))
                self.lang_group.addAction(a)
                self.lang_actions[name] = a

        # ------------------------------------------------ Ayarlar
        m = mb.addMenu("Ayarlar")
        self._act(m, "Tercihler…", self.preferences, "Ctrl+,", role=R.PreferencesRole)
        self._act(m, "Stil Yapılandırıcı…", self.style_configurator)
        self._act(m, "Kısayol Eşleyici…", self.shortcut_mapper)
        sub = m.addMenu("Tema")
        self.theme_group = QActionGroup(self)
        self.theme_actions = {}
        for name in themes.THEMES:
            a = self._act(sub, name, None, None, True, name == self.cfg.get("theme"))
            a.triggered.connect(lambda _=False, n=name: self.set_theme(n))
            self.theme_group.addAction(a)
            self.theme_actions[name] = a
        m.addSeparator()
        self._act(m, "Araç Çubuğunu Göster", lambda on: (self.cfg.set("toolbar", on), self._apply_chrome_settings()),
                  None, True, self.cfg.get("toolbar"))
        self._act(m, "Ayarlar Klasörünü Aç", lambda: self._open_path(data_dir()))

        # ------------------------------------------------ Araçlar
        m = mb.addMenu("Araçlar")
        sub = m.addMenu("Özet (Hash) Üret")
        for algo in tools.HASHES:
            self._act(sub, f"{algo} — seçim / belge", lambda a=algo: self.hash_text(a))
        sub.addSeparator()
        for algo in tools.HASHES:
            self._act(sub, f"{algo} — dosyalardan…", lambda a=algo: self.hash_files(a))
        sub = m.addMenu("Dönüştür")
        for name, fn in tools.TRANSFORMS.items():
            self._act(sub, name, lambda f=fn, n=name: self.transform(f, n))
        sub = m.addMenu("JSON")
        self._act(sub, "Biçimlendir (Pretty)", lambda: self.transform(tools.json_pretty, "JSON"), "Ctrl+Alt+M")
        self._act(sub, "Sıkıştır (Minify)", lambda: self.transform(tools.json_minify, "JSON"))
        self._act(sub, "Anahtarları Sırala", lambda: self.transform(tools.json_sort, "JSON"))
        self._act(sub, "Doğrula", self.json_validate)
        self._act(m, "XML Biçimlendir", lambda: self.transform(tools.xml_pretty, "XML"))
        m.addSeparator()
        self._act(m, "Karşılaştır…", self.compare_dialog, "Ctrl+Alt+C")
        self._act(m, "UUID Ekle", lambda: self.insert_text(tools.new_uuid()))
        self._act(m, "Belge İstatistikleri…", self.document_summary)

        # ------------------------------------------------ Makrolar
        m = mb.addMenu("Makrolar")
        self.macro_menu = m
        self.act_rec = self._act(m, "Kaydı Başlat", self.macro_start, "Ctrl+Shift+Alt+R", icon="rec")
        self.act_stop = self._act(m, "Kaydı Durdur", self.macro_stop, "Ctrl+Shift+Alt+S", icon="stop")
        self.act_play = self._act(m, "Oynat", self.macro_play, "Ctrl+Shift+P", icon="play")
        self.act_play_multi = self._act(m, "Makroyu Çoklu Çalıştır…", self.macro_run_multi, None, icon="play_multi")
        self.act_save_macro = self._act(m, "Geçerli Makroyu Kaydet…", self.macro_save, None, icon="save_macro")
        self.saved_macros_sep = m.addSeparator()
        m.aboutToShow.connect(self._fill_macro_menu)
        self._macro_state()

        # ------------------------------------------------ Çalıştır
        m = mb.addMenu("Çalıştır")
        self.act_run = self._act(m, "Çalıştır…", self.run_dialog, "F5", icon="run")
        self._act(m, "Dosyayı Çalıştır (Çıktı paneli)", self.run_current_file, ["Ctrl+F5", "Meta+R"])
        self._act(m, "Çalışan İşlemi Durdur", self.output_panel.stop, "Meta+C")
        m.addSeparator()
        self._act(m, "Varsayılan Tarayıcıda Aç", lambda: self.open_in_app(None))
        self._act(m, "Safari'de Aç", lambda: self.open_in_app("Safari"))
        self._act(m, "Google Chrome'da Aç", lambda: self.open_in_app("Google Chrome"))
        self._act(m, "Firefox'ta Aç", lambda: self.open_in_app("Firefox"))
        self._act(m, "Microsoft Edge'de Aç", lambda: self.open_in_app("Microsoft Edge"))
        m.addSeparator()
        self._act(m, "Terminal'de Klasörü Aç", lambda: self.open_terminal(self.current_editor()))
        self._act(m, "Google'da Ara (seçim)", lambda: self.web_search("https://www.google.com/search?q="))
        self._act(m, "Vikipedi'de Ara (seçim)", lambda: self.web_search("https://tr.wikipedia.org/w/index.php?search="))
        self.run_history_menu = m.addMenu("Son Komutlar")
        self.run_history_menu.aboutToShow.connect(self._fill_run_history)

        # ------------------------------------------------ Eklentiler
        m = mb.addMenu("Eklentiler")
        self.plugins_menu = m
        self.plugins_sep = m.addSeparator()
        self._act(m, "Eklenti Klasörünü Aç", lambda: self._open_path(plugins_dir()))
        self._act(m, "Eklentileri Yeniden Yükle", self._load_plugins)

        # ------------------------------------------------ Pencereler
        m = mb.addMenu("Pencereler")
        self.windows_menu = m
        m.aboutToShow.connect(self._fill_windows_menu)

        # ------------------------------------------------ ?
        m = mb.addMenu("?")
        self._act(m, "Klavye Kısayolları", self.show_shortcuts, "F1")
        self._act(m, "Eklenti Yazma Rehberi", self.plugin_help)
        self._act(m, f"{APP_NAME} Hakkında", self.about, role=R.AboutRole)

    def _build_toolbar(self):
        tb = QToolBar("Araç Çubuğu", self)
        tb.setObjectName("MainToolbar")
        tb.setMovable(True)
        tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        groups = [
            [self.act_new, self.act_open, self.act_save, self.act_save_all, self.act_close,
             self.act_close_all, self.act_print],
            [self.act_cut, self.act_copy, self.act_paste],
            [self.act_undo, self.act_redo],
            [self.act_find, self.act_replace],
            [self.act_zoom_in, self.act_zoom_out],
            [self.act_sync],
            [self.act_wrap, self.act_all_chars, self.act_guides, self.act_column],
            [self.map_panel.toggleViewAction(), self.func_panel.toggleViewAction(),
             self.folder_panel.toggleViewAction(), self.doclist_panel.toggleViewAction()],
            [self.act_monitor],
            [self.act_rec, self.act_stop, self.act_play, self.act_play_multi, self.act_save_macro],
            [self.act_run],
        ]
        for i, g in enumerate(groups):
            if i:
                tb.addSeparator()
            for a in g:
                tb.addAction(a)
                sc = a.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
                a.setToolTip(a.text().replace("…", "") + (f"  ({sc})" if sc else ""))
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, tb)
        self.toolbar = tb

    def _apply_shortcut_overrides(self):
        try:
            over = json.loads(self.cfg.get("shortcuts") or "{}")
        except ValueError:
            over = {}
        for key, seqs in over.items():
            a = self.registry.get(key)
            if a is not None:
                a.setShortcuts([QKeySequence(s) for s in seqs])

    def _load_plugins(self):
        for sub in self.plugin_menus:
            self.plugins_menu.removeAction(sub.menuAction())
        self.plugin_menus = []
        tmp = QMenu(self)
        loaded, errors = load_plugins(self, tmp)
        for a in list(tmp.actions()):
            self.plugins_menu.insertAction(self.plugins_sep, a)
            if a.menu():
                self.plugin_menus.append(a.menu())
        if errors:
            msgbox.warning(self, APP_NAME, "Bazı eklentiler yüklenemedi:\n\n" + "\n".join(errors)[:3000])
        self.statusBar().showMessage(f"{len(loaded)} eklenti yüklendi.", 3000)

    # ================================================================ sekme / görünüm yönetimi
    def _create_editor(self, share_from=None):
        ed = Editor(self.cfg, self, share_from=share_from)
        ed.zoomTo(self.zoom)
        if self.column_mode:
            ed.set_column_mode(True)
        ed.statusChanged.connect(self._update_status_if_current)
        ed.titleChanged.connect(lambda e=ed: self._update_tab_title(e, True))
        ed.filesDropped.connect(self.open_files)
        ed.textChanged.connect(self.func_panel.schedule)
        ed.verticalScrollBar().valueChanged.connect(lambda _v, e=ed: self._on_scroll(e, True))
        ed.horizontalScrollBar().valueChanged.connect(lambda _v, e=ed: self._on_scroll(e, False))
        return ed

    def new_tab(self, focus=True, view=None):
        view = view or self.active_view
        ed = self._create_editor()
        self._add_to_view(ed, view, focus)
        return ed

    def _add_to_view(self, ed, view, focus=True):
        if view.index == 1:
            view.show()
        idx = view.addTab(ed, ed.display_name())
        if ed.pinned:
            self._move_pinned_front(view)
        self._update_tab_title(ed)
        if focus:
            self.set_active_view(view)
            view.setCurrentIndex(view.indexOf(ed))
            ed.setFocus()
        self.doclist_panel.refresh()
        return idx

    def _move_pinned_front(self, view):
        pinned = [view.widget(i) for i in range(view.count()) if view.widget(i).pinned]
        for n, ed in enumerate(pinned):
            view.tabBar().moveTab(view.indexOf(ed), n)

    def _is_pristine(self, ed):
        return ed is not None and ed.file_path is None and not ed.isModified() and ed.length() == 0 \
            and not self.siblings(ed)

    def _update_tab_title(self, ed, include_siblings=False):
        targets = [ed] + (self.siblings(ed) if include_siblings else [])
        for e in targets:
            v = self.view_of(e)
            if v is None:
                continue
            idx = v.indexOf(e)
            name = e.display_name()
            v.setTabText(idx, ("📌 " if e.pinned else "") + name)
            v.setTabIcon(idx, self.tab_icon(e))
            v.setTabToolTip(idx, "<span>" + html.escape(e.file_path or name) +
                            ("  [değiştirildi]" if e.isModified() else "") + "</span>")
        if ed is self.current_editor() or (include_siblings and self.current_editor() in targets):
            self._update_window_title()

    def _update_window_title(self):
        ed = self.current_editor()
        if ed is None:
            self.setWindowTitle(APP_NAME)
            return
        self.setWindowFilePath(ed.file_path or "")
        title = ed.file_path or ed.display_name()
        self.setWindowTitle(f"{title}[*] — {APP_NAME}")
        self.setWindowModified(ed.isModified())

    def _cycle_tab(self, step):
        n = self.tabs.count()
        if n:
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + step) % n)

    def _switch_view(self):
        other = self.views[1 - self.active_view.index]
        if other.count():
            self.set_active_view(other)
            other.currentWidget().setFocus()

    def toggle_pin(self, ed):
        ed.pinned = not ed.pinned
        self._move_pinned_front(self.view_of(ed))
        self._update_tab_title(ed)

    def toggle_readonly(self, ed, on=None):
        if ed is None:
            return
        ed.setReadOnly((not ed.isReadOnly()) if on is None else on)
        self._update_tab_title(ed, True)
        self.update_status()

    def move_to_other_view(self, ed):
        if ed is None:
            return
        src = self.view_of(ed)
        dst = self.views[1 - src.index]
        src.removeTab(src.indexOf(ed))
        self._add_to_view(ed, dst, focus=True)
        self._after_view_change()

    def clone_to_other_view(self, ed):
        if ed is None:
            return
        src = self.view_of(ed)
        dst = self.views[1 - src.index]
        for e in self.siblings(ed):
            if self.view_of(e) is dst:
                self.activate_editor(e)
                return
        clone = self._create_editor(share_from=ed)
        clone.pinned = False
        self._add_to_view(clone, dst, focus=True)
        line, idx = ed.getCursorPosition()
        clone.setCursorPosition(line, idx)
        clone.setFirstVisibleLine(ed.firstVisibleLine())

    def _after_view_change(self):
        v0, v1 = self.views
        if v0.count() == 0 and v1.count() > 0:
            for ed in [v1.widget(i) for i in range(v1.count())]:
                v1.removeTab(v1.indexOf(ed))
                v0.addTab(ed, ed.display_name())
                self._update_tab_title(ed)
        if v1.count() == 0:
            v1.hide()
            self.set_active_view(v0)
        if v0.count() == 0:
            self.set_active_view(v0)
            self.new_tab()
        self.doclist_panel.refresh()

    def _toggle_split_orientation(self, on):
        self.splitter.setOrientation(Qt.Orientation.Vertical if on else Qt.Orientation.Horizontal)

    # ---- senkron kaydırma
    def _pair(self):
        a, b = self.views[0].currentWidget(), self.views[1].currentWidget()
        return (a, b) if isinstance(a, Editor) and isinstance(b, Editor) and self.views[1].isVisible() else (None, None)

    def _toggle_sync_v(self, on):
        a, b = self._pair()
        if on and a is None:
            self.statusBar().showMessage("Senkron kaydırma için iki görünümde de belge olmalı.", 4000)
        if a is not None:
            self._sync_offset = (b.firstVisibleLine() - a.firstVisibleLine(), self._sync_offset[1])

    def _toggle_sync_h(self, on):
        a, b = self._pair()
        if a is not None:
            self._sync_offset = (self._sync_offset[0],
                                 b.horizontalScrollBar().value() - a.horizontalScrollBar().value())

    def _on_scroll(self, ed, vertical):
        if self._syncing:
            return
        if vertical and not self.act_sync.isChecked():
            return
        if not vertical and not self.act_sync_h.isChecked():
            return
        a, b = self._pair()
        if a is None or ed not in (a, b):
            return
        other = b if ed is a else a
        sign = 1 if ed is a else -1
        self._syncing = True
        try:
            if vertical:
                other.setFirstVisibleLine(max(0, ed.firstVisibleLine() + sign * self._sync_offset[0]))
            else:
                other.horizontalScrollBar().setValue(ed.horizontalScrollBar().value() + sign * self._sync_offset[1])
        finally:
            self._syncing = False

    # ================================================================ dosya işlemleri
    def open_dialog(self):
        ed = self.current_editor()
        start = os.path.dirname(ed.file_path) if ed and ed.file_path else self.last_dir
        paths, _ = QFileDialog.getOpenFileNames(self, "Aç", start, FILE_FILTERS)
        self.open_files(paths)

    def open_files(self, paths):
        last = None
        for p in paths:
            last = self.open_file(p) or last
        return last

    def open_file(self, path, encoding=None, focus=True):
        path = os.path.abspath(os.path.expanduser(path))
        existing = self.editor_for_path(path)
        if existing is not None and encoding is None:
            if focus:
                self.activate_editor(existing)
            return existing
        if os.path.isdir(path):
            self.folder_panel.set_root(path)
            self.folder_panel.show()
            return None
        if not os.path.exists(path):
            r = msgbox.question(self, APP_NAME, f"“{path}” bulunamadı.\nOluşturulsun mu?")
            if r != QMessageBox.StandardButton.Yes:
                return None
            try:
                open(path, "a").close()
            except OSError as e:
                msgbox.critical(self, APP_NAME, f"Dosya oluşturulamadı:\n{e}")
                return None
        try:
            text, enc, eol = read_file(path, encoding)
        except (OSError, IOError) as e:
            msgbox.critical(self, APP_NAME, f"Dosya açılamadı:\n{path}\n\n{e}")
            return None

        cur = self.current_editor()
        if existing is not None:
            ed = existing
        elif self._is_pristine(cur) and self.active_view.count() == 1:
            ed = cur
        else:
            ed = self.new_tab(focus=False)
        ed.file_path = path
        ed.encoding = enc
        first_line = text[:300].split("\n", 1)[0]
        ed.set_language(languages.language_for_path(path, first_line))
        ed.load_text(text)
        ed.set_eol(eol)
        ed.disk_mtime = os.path.getmtime(path)
        if not os.access(path, os.W_OK):
            ed.setReadOnly(True)
        self._watch(path)
        self._update_tab_title(ed)
        self.add_recent(path)
        self.last_dir = os.path.dirname(path)
        if focus:
            self.activate_editor(ed)
        self.update_status()
        self.doclist_panel.refresh()
        return ed

    def _watch(self, path):
        if path and path not in self.watcher.files() and os.path.exists(path):
            self.watcher.addPath(path)

    def _unwatch(self, path):
        if path and path in self.watcher.files():
            self.watcher.removePath(path)

    def save(self, ed=None):
        ed = ed or self.current_editor()
        if ed is None:
            return False
        if not ed.file_path:
            return self.save_as(ed)
        return self._write(ed, ed.file_path)

    def save_as(self, ed=None):
        ed = ed or self.current_editor()
        if ed is None:
            return False
        start = ed.file_path or os.path.join(self.last_dir, ed.untitled_name + ".txt")
        path, _ = QFileDialog.getSaveFileName(self, "Farklı Kaydet", start, FILE_FILTERS)
        if not path:
            return False
        old = ed.file_path
        if not self._write(ed, path):
            return False
        if old and old != path:
            self._unwatch(old)
        for e in [ed] + self.siblings(ed):
            e.file_path = path
            if e.language == languages.PLAIN or not old:
                e.set_language(languages.language_for_path(path, ed.text(0)))
        self._watch(path)
        self.add_recent(path)
        self._update_tab_title(ed, True)
        self.update_status()
        return True

    def save_copy(self):
        ed = self.current_editor()
        if ed is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Kopyasını Kaydet", ed.file_path or self.last_dir, FILE_FILTERS)
        if path:
            try:
                write_file(path, ed.text(), ed.encoding)
                self.statusBar().showMessage(f"Kopya kaydedildi: {path}", 4000)
            except OSError as e:
                msgbox.critical(self, APP_NAME, f"Kaydedilemedi:\n{e}")

    def _write(self, ed, path):
        text = ed.text()
        if not can_encode(text, ed.encoding):
            r = msgbox.warning(
                self, APP_NAME,
                f"Metin, “{ed.encoding}” kodlamasında gösterilemeyen karakterler içeriyor.\n"
                "UTF-8 olarak kaydedilsin mi?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel)
            if r == QMessageBox.StandardButton.Cancel:
                return False
            if r == QMessageBox.StandardButton.Yes:
                ed.encoding = "UTF-8"
        self._unwatch(path)
        try:
            write_file(path, text, ed.encoding)
        except OSError as e:
            msgbox.critical(self, APP_NAME, f"Kaydedilemedi:\n{path}\n\n{e}")
            self._watch(path)
            return False
        mtime = os.path.getmtime(path)
        for e in [ed] + self.siblings(ed):
            e.disk_mtime = mtime
            e.encoding = ed.encoding
            e.setModified(False)
        self._watch(path)
        self.last_dir = os.path.dirname(path)
        self.statusBar().showMessage(f"Kaydedildi: {path}", 3000)
        self._update_tab_title(ed, True)
        self.update_status()
        return True

    def save_all(self):
        seen = set()
        for ed in self.all_editors():
            ptr = self.doc_ptr(ed)
            if ed.isModified() and ptr not in seen:
                seen.add(ptr)
                self.activate_editor(ed)
                if not self.save(ed):
                    return False
        return True

    def rename_editor(self, ed):
        if ed is None:
            return
        if not ed.file_path:
            name, ok = QInputDialog.getText(self, "Yeniden Adlandır", "Sekme adı:", text=ed.untitled_name)
            if ok and name.strip():
                for e in [ed] + self.siblings(ed):
                    e.untitled_name = name.strip()
                self._update_tab_title(ed, True)
            return
        name, ok = QInputDialog.getText(self, "Yeniden Adlandır", "Yeni dosya adı:",
                                        text=os.path.basename(ed.file_path))
        if not ok or not name.strip():
            return
        new_path = os.path.join(os.path.dirname(ed.file_path), name.strip())
        if os.path.exists(new_path):
            msgbox.warning(self, APP_NAME, "Bu adda bir dosya zaten var.")
            return
        self._unwatch(ed.file_path)
        try:
            os.rename(ed.file_path, new_path)
        except OSError as e:
            msgbox.critical(self, APP_NAME, f"Yeniden adlandırılamadı:\n{e}")
            self._watch(ed.file_path)
            return
        for e in [ed] + self.siblings(ed):
            e.file_path = new_path
            e.set_language(languages.language_for_path(new_path, ed.text(0)))
        self._watch(new_path)
        self._update_tab_title(ed, True)

    def trash_current(self):
        ed = self.current_editor()
        if ed is None or not ed.file_path:
            return
        path = ed.file_path
        r = msgbox.question(self, APP_NAME, f"“{os.path.basename(path)}” çöp kutusuna taşınsın ve kapatılsın mı?")
        if r != QMessageBox.StandardButton.Yes:
            return
        self._unwatch(path)
        from PyQt6.QtCore import QFile
        ok = QFile.moveToTrash(path)
        if isinstance(ok, tuple):
            ok = ok[0]
        if not ok:
            msgbox.warning(self, APP_NAME, f"Çöp kutusuna taşınamadı:\n{path}")
            self._watch(path)
            return
        for e in [ed] + self.siblings(ed):
            self.close_editor(e, ask=False)

    def maybe_save(self, ed):
        if not ed.isModified() or self.siblings(ed):
            return True
        self.activate_editor(ed)
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(f"“{ed.display_name()}” belgesindeki değişiklikler kaydedilsin mi?")
        box.setInformativeText("Kaydetmezseniz değişiklikler kaybolur.")
        save = box.addButton("Kaydet", QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton("Kaydetme", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("İptal", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(save)
        box.exec()
        clicked = box.clickedButton()
        if clicked is save:
            return self.save(ed)
        return clicked is discard

    def close_editor(self, ed, ask=True):
        if ed is None:
            return False
        if ask and not self.maybe_save(ed):
            return False
        sibs = self.siblings(ed)
        if not sibs:
            self._unwatch(ed.file_path)
        if self.macro_rec is not None and self.macro_rec.parent() is ed:
            self.macro_stop()
        v = self.view_of(ed)
        if self.map_panel.source is ed:
            self.map_panel.attach(None)
        if v is not None:
            v.removeTab(v.indexOf(ed))
        ed.deleteLater()
        self._after_view_change()
        return True

    def close_all(self, include_pinned=False):
        for ed in list(self.all_editors()):
            if ed.pinned and not include_pinned:
                continue
            if not self.close_editor(ed):
                return False
        return True

    def close_others(self, keep):
        for ed in list(self.all_editors()):
            if ed is not keep and not ed.pinned and not self.close_editor(ed):
                return

    def close_side(self, ed, left):
        v = self.view_of(ed)
        if v is None:
            return
        i = v.indexOf(ed)
        targets = [v.widget(j) for j in (range(0, i) if left else range(i + 1, v.count()))]
        for e in targets:
            if not e.pinned and not self.close_editor(e):
                return

    def close_unchanged(self):
        for ed in list(self.all_editors()):
            if not ed.isModified() and not ed.pinned:
                self.close_editor(ed, ask=False)

    def reload_editor(self, ed):
        if ed and ed.file_path:
            if ed.isModified():
                r = msgbox.question(self, APP_NAME, "Kaydedilmemiş değişiklikler kaybolacak. Yeniden yüklensin mi?")
                if r != QMessageBox.StandardButton.Yes:
                    return
            self._reload(ed)

    def _reload(self, ed, encoding=None, to_end=False):
        try:
            text, enc, eol = read_file(ed.file_path, encoding)
        except (OSError, IOError) as e:
            msgbox.critical(self, APP_NAME, f"Yeniden yüklenemedi:\n{e}")
            return
        line, idx = ed.getCursorPosition()
        first = ed.firstVisibleLine()
        marks = ed.bookmarked_lines()
        ro = ed.isReadOnly()
        ed.setReadOnly(False)
        ed.encoding = enc
        ed.beginUndoAction()
        ed.load_text(text, keep_undo=True)
        ed.endUndoAction()
        ed.setReadOnly(ro)
        ed.setModified(False)
        ed.set_eol(eol)
        ed.set_bookmarks(marks)
        if to_end:
            ed.setCursorPosition(ed.lines() - 1, 0)
            ed.ensureLineVisible(ed.lines() - 1)
        else:
            line = min(line, ed.lines() - 1)
            ed.setCursorPosition(line, min(idx, len(ed.text(line))))
            ed.setFirstVisibleLine(first)
        mtime = os.path.getmtime(ed.file_path)
        for e in [ed] + self.siblings(ed):
            e.disk_mtime = mtime
        self._update_tab_title(ed, True)
        self.update_status()

    def _on_file_changed(self, path):
        ed = self.editor_for_path(path)
        if ed is None or path in self._prompting:
            return
        if not os.path.exists(path):
            QTimer.singleShot(400, lambda: self._check_removed(path))
            return
        self._watch(path)
        mtime = os.path.getmtime(path)
        if ed.disk_mtime is not None and abs(mtime - ed.disk_mtime) < 1e-3:
            return
        if ed.monitoring or any(e.monitoring for e in self.siblings(ed)):
            self._reload(ed, to_end=True)
            return
        ed.disk_mtime = mtime
        self._prompting.add(path)
        try:
            msg = f"“{path}”\n\nbaşka bir program tarafından değiştirildi. Yeniden yüklensin mi?"
            if ed.isModified():
                msg += "\n\n(Bu sekmedeki kaydedilmemiş değişiklikler kaybolur.)"
            self.activate_editor(ed)
            r = msgbox.question(self, APP_NAME, msg)
            if r == QMessageBox.StandardButton.Yes:
                self._reload(ed)
        finally:
            self._prompting.discard(path)

    def _check_removed(self, path):
        ed = self.editor_for_path(path)
        if ed is None:
            return
        if os.path.exists(path):
            self._on_file_changed(path)
            return
        if path in self._prompting:
            return
        self._prompting.add(path)
        try:
            r = msgbox.question(self, APP_NAME, f"“{path}” diskten silinmiş.\nEditörde açık tutulsun mu?")
            if r == QMessageBox.StandardButton.No:
                for e in [ed] + self.siblings(ed):
                    self.close_editor(e, ask=False)
            else:
                ed.mark_dirty()
        finally:
            self._prompting.discard(path)

    def _toggle_monitor(self, on):
        ed = self.current_editor()
        if ed is None:
            return
        if on and not ed.file_path:
            self.statusBar().showMessage("İzleme yalnızca diskteki dosyalar için kullanılabilir.", 3000)
            self.act_monitor.setChecked(False)
            return
        if ed.monitoring == on:
            return
        ed.monitoring = on
        ed.setReadOnly(on)
        if on:
            self._reload(ed, to_end=True)
        self._update_tab_title(ed, True)
        self.statusBar().showMessage("Belge izleniyor (tail -f)" if on else "İzleme kapatıldı", 3000)

    def reveal_in_finder(self, ed):
        if ed is None or not ed.file_path:
            return
        if sys.platform == "darwin":
            subprocess.run(["open", "-R", ed.file_path], check=False)
        else:
            subprocess.run(["xdg-open", os.path.dirname(ed.file_path)], check=False)

    def open_terminal(self, ed):
        folder = os.path.dirname(ed.file_path) if ed and ed.file_path else self.last_dir
        if sys.platform == "darwin":
            subprocess.run(["open", "-a", "Terminal", folder], check=False)

    def _open_path(self, path):
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", path], check=False)

    def copy_path(self, kind):
        ed = self.current_editor()
        if ed is None:
            return
        if not ed.file_path:
            QApplication.clipboard().setText(ed.untitled_name)
            return
        val = {"full": ed.file_path, "name": os.path.basename(ed.file_path),
               "dir": os.path.dirname(ed.file_path)}[kind]
        QApplication.clipboard().setText(val)
        self.statusBar().showMessage(f"Kopyalandı: {val}", 3000)

    def print_current(self):
        ed = self.current_editor()
        if ed is None:
            return
        try:
            from PyQt6.Qsci import QsciPrinter
            from PyQt6.QtPrintSupport import QPrintDialog
        except ImportError:
            msgbox.warning(self, APP_NAME, "Yazdırma desteği bulunamadı.")
            return
        printer = QsciPrinter()
        printer.setDocName(ed.display_name())
        printer.setMagnification(-1)
        dlg = QPrintDialog(printer, self)
        if dlg.exec():
            printer.printRange(ed)

    # ---- son açılanlar
    def add_recent(self, path):
        items = [p for p in self.cfg.get("recent_files") if p != path]
        items.insert(0, path)
        self.cfg.set("recent_files", items[:20])

    def _fill_recent_menu(self):
        self.recent_menu.clear()
        items = [p for p in self.cfg.get("recent_files") if os.path.exists(p)]
        if not items:
            a = self.recent_menu.addAction("(boş)")
            a.setEnabled(False)
            return
        for i, p in enumerate(items):
            self.recent_menu.addAction(f"{i + 1}. {p}", lambda pp=p: self.open_file(pp))
        self.recent_menu.addSeparator()
        self.recent_menu.addAction("Tümünü Aç", lambda: self.open_files(items))
        self.recent_menu.addAction("Listeyi Temizle", lambda: self.cfg.set("recent_files", []))

    # ================================================================ düzen yardımcıları
    def insert_text(self, text):
        ed = self.current_editor()
        if ed is None or ed.isReadOnly():
            return
        ed.removeSelectedText()
        line, idx = ed.getCursorPosition()
        ed.insert(text)
        ed.setCursorPosition(line, idx + len(text))

    @staticmethod
    def _long_date():
        days = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
        months = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
                  "Eylül", "Ekim", "Kasım", "Aralık"]
        n = datetime.datetime.now()
        return f"{n.day} {months[n.month - 1]} {n.year} {days[n.weekday()]} {n:%H:%M:%S}"

    def _indent(self, inc):
        def f():
            ed = self.current_editor()
            if ed is None:
                return
            l1, l2 = ed._selected_line_range()
            ed.beginUndoAction()
            for ln in range(l1, l2 + 1):
                (ed.indent if inc else ed.unindent)(ln)
            ed.endUndoAction()
        return f

    def _insert_blank(self, above):
        def f():
            ed = self.current_editor()
            if ed is None:
                return
            line, _ = ed.getCursorPosition()
            eol = ed._eol_str()
            if above:
                ed.insertAt(eol, line, 0)
                ed.setCursorPosition(line, 0)
            else:
                end = len(ed.text(line).rstrip("\r\n"))
                ed.insertAt(eol, line, end)
                ed.setCursorPosition(line + 1, 0)
        return f

    def _multi_select(self, all_matches):
        ed = self.current_editor()
        if ed is None:
            return
        ed.SendScintilla(SB.SCI_SETSEARCHFLAGS, 0)
        ed.SendScintilla(SCI_TARGETWHOLEDOCUMENT)
        ed.SendScintilla(SCI_MULTIPLESELECTADDEACH if all_matches else SCI_MULTIPLESELECTADDNEXT)
        self.update_status()

    def _fold_current(self):
        ed = self.current_editor()
        if ed:
            line, _ = ed.getCursorPosition()
            ed.foldLine(line)

    def _bookmark_nav(self, forward):
        ed = self.current_editor()
        if ed and not ed.goto_bookmark(forward):
            self.statusBar().showMessage("Yer imi yok.", 2000)

    def _bookmark_copy(self):
        ed = self.current_editor()
        if ed:
            QApplication.clipboard().setText(ed.bookmarked_text())

    def _bookmark_cut(self):
        ed = self.current_editor()
        if ed:
            QApplication.clipboard().setText(ed.bookmarked_text())
            ed.remove_lines(False)

    def set_column_mode(self, on):
        self.column_mode = bool(on)
        for ed in self.all_editors():
            ed.set_column_mode(on)
        self.statusBar().showMessage(
            "Sütun seçim modu AÇIK — sürükleyerek veya ⇧ + ok tuşlarıyla dikey seçim yapın" if on
            else "Sütun seçim modu kapalı (⌥ + sürükle ile yine dikey seçim yapabilirsiniz)", 4000)
        self.update_status()

    def cursors_at_line_ends(self):
        """Seçili her satırın sonuna bir imleç koyar (çok satırlı düzenleme)."""
        ed = self.current_editor()
        if ed is None:
            return
        l1, l2 = ed._selected_line_range()
        if l1 == l2:
            return
        ed.SendScintilla(SB.SCI_CLEARSELECTIONS)
        first = True
        for ln in range(l1, l2 + 1):
            pos = ed.SendScintilla(SB.SCI_GETLINEENDPOSITION, ln)
            if first:
                ed.SendScintilla(SB.SCI_SETSELECTION, pos, pos)
                first = False
            else:
                ed.SendScintilla(SB.SCI_ADDSELECTION, pos, pos)
        self.update_status()

    def column_editor(self):
        ed = self.current_editor()
        if ed is None or ed.isReadOnly():
            return
        dlg = tools.ColumnEditorDialog(self)
        if dlg.exec():
            ed.column_insert(dlg.generator())

    # ================================================================ ara
    def find_dialog(self):
        if self._find_dialog is None:
            self._find_dialog = FindDialog(self)
        return self._find_dialog

    def find_again(self, forward):
        d = self.find_dialog()
        if not d.has_pattern():
            d.open_tab(FindDialog.TAB_FIND)
            return
        d.find_next(forward)

    def find_selected(self, forward):
        ed = self.current_editor()
        if ed is None:
            return
        word = ed.current_word()
        if word:
            self.find_dialog().find_cb.setCurrentText(word)
            self.find_dialog().find_next(forward)

    def find_in_folder(self, folder):
        d = self.find_dialog()
        d.open_tab(FindDialog.TAB_FIF)
        d.dir_cb.setCurrentText(folder)

    def use_selection_for_find(self):
        ed = self.current_editor()
        if ed and ed.hasSelectedText():
            self.find_dialog().find_cb.setCurrentText(ed.selectedText())
            self.statusBar().showMessage(f"Aranan: {ed.selectedText()}", 2500)

    def goto_line_dialog(self):
        ed = self.current_editor()
        if ed is None:
            return
        line, _ = ed.getCursorPosition()
        n, ok = QInputDialog.getInt(self, "Satıra Git", f"Satır numarası (1 – {ed.lines()}):",
                                    line + 1, 1, max(1, ed.lines()))
        if ok:
            ed.goto_line(n)

    def toggle_results(self):
        self.results_panel.setVisible(not self.results_panel.isVisible())

    def app_beep(self):
        QApplication.beep()

    # ================================================================ görünüm / dil / kodlama
    def _toggle_cfg(self, key, on):
        self.cfg.set(key, on)
        for ed in self.all_editors():
            ed.apply_settings()
        self.act_all_chars.blockSignals(True)
        self.act_all_chars.setChecked(self.cfg.get("show_ws") and self.cfg.get("show_eol"))
        self.act_all_chars.blockSignals(False)
        self.map_panel.attach(self.current_editor())

    def _toggle_all_chars(self, on):
        for a, key in ((self.act_ws, "show_ws"), (self.act_eol, "show_eol")):
            a.blockSignals(True)
            a.setChecked(on)
            a.blockSignals(False)
            self.cfg.set(key, on)
        for ed in self.all_editors():
            ed.apply_settings()

    def _toggle_on_top(self, on):
        self.cfg.set("always_on_top", on)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on)
        self.show()

    def _toggle_fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def _toggle_distraction_free(self):
        entering = not getattr(self, "_df_state", None)
        if entering:
            self._df_state = (self.saveState(), self.toolbar.isVisible(), self.statusBar().isVisible())
            for d in self.findChildren(QDockWidget):
                d.hide()
            self.toolbar.hide()
            self.statusBar().hide()
            self.menuBar().setVisible(sys.platform == "darwin")
            self.showFullScreen()
        else:
            state, tb, sb = self._df_state
            self._df_state = None
            self.restoreState(state)
            self.toolbar.setVisible(tb)
            self.statusBar().setVisible(sb)
            self.menuBar().setVisible(True)
            self.showNormal()

    def set_zoom(self, level):
        self.zoom = max(-8, min(20, level))
        for ed in self.all_editors():
            ed.zoomTo(self.zoom)
        self.statusBar().showMessage(f"Yakınlaştırma: {self.zoom:+d}", 1500)

    def set_theme(self, name):
        self.cfg.set("theme", name)
        for ed in self.all_editors():
            ed.apply_settings()
        self.apply_app_style()
        if name in self.theme_actions:
            self.theme_actions[name].setChecked(True)
        self.map_panel.attach(self.current_editor())

    def set_language(self, name):
        ed = self.current_editor()
        if ed:
            for e in [ed] + self.siblings(ed):
                e.set_language(name)
            self.update_status()
            self.func_panel.schedule()
            self.map_panel.attach(ed)

    def detect_language(self):
        ed = self.current_editor()
        if ed:
            self.set_language(languages.language_for_path(ed.file_path or "", ed.text(0)))

    def convert_encoding(self, name):
        ed = self.current_editor()
        if ed is None:
            return
        if not can_encode(ed.text(), name):
            msgbox.warning(self, APP_NAME,
                                f"Belgede “{name}” ile gösterilemeyen karakterler var; kaydederken bunlar '?' olur.")
        if ed.encoding != name:
            for e in [ed] + self.siblings(ed):
                e.encoding = name
            ed.mark_dirty()
        self.update_status()

    def reload_with_encoding(self, name):
        ed = self.current_editor()
        if ed is None or not ed.file_path:
            msgbox.information(self, APP_NAME, "Önce dosyanın diske kaydedilmiş olması gerekir.")
            return
        if ed.isModified():
            r = msgbox.question(self, APP_NAME, "Kaydedilmemiş değişiklikler kaybolacak. Devam edilsin mi?")
            if r != QMessageBox.StandardButton.Yes:
                return
        self._reload(ed, encoding=name)

    def convert_eol(self, key):
        ed = self.current_editor()
        if ed:
            ed.set_eol(key, convert=True)
            for e in self.siblings(ed):
                e.set_eol(key)
        self.update_status()

    def preferences(self):
        dlg = tools.PreferencesDialog(self.cfg, self)
        if dlg.exec():
            dlg.save()
            for ed in self.all_editors():
                ed.apply_settings()
            self.apply_app_style()
            self._session_timer.start(max(5, self.cfg.get("autosave_secs")) * 1000)

    def style_configurator(self):
        dlg = tools.StyleConfigurator(self.cfg, self)
        if dlg.exec():
            dlg.save()
            self.set_theme(self.cfg.get("theme"))

    def shortcut_mapper(self):
        dlg = tools.ShortcutMapper(self.registry, self.default_shortcuts, self)
        if dlg.exec():
            over = dlg.overrides()
            self.cfg.set("shortcuts", json.dumps(over, ensure_ascii=False))
            for key, a in self.registry.items():
                seqs = over.get(key, self.default_shortcuts.get(key, []))
                a.setShortcuts([QKeySequence(s) for s in seqs])

    # ================================================================ araçlar
    def _target_text(self, ed):
        """(metin, seçim_mi)"""
        if ed.hasSelectedText():
            return ed.selectedText(), True
        return ed.text(), False

    def transform(self, fn, name):
        ed = self.current_editor()
        if ed is None or ed.isReadOnly():
            return
        text, is_sel = self._target_text(ed)
        try:
            out = fn(text)
        except Exception as e:  # noqa: BLE001
            msgbox.warning(self, APP_NAME, f"{name} işlemi başarısız:\n{e}")
            return
        ed.beginUndoAction()
        if not is_sel:
            ed.selectAll()
        ed.replaceSelectedText(out)
        ed.endUndoAction()
        if name in ("JSON", "XML") and not is_sel and ed.language == languages.PLAIN:
            self.set_language(name)

    def json_validate(self):
        ed = self.current_editor()
        if ed is None:
            return
        text, _ = self._target_text(ed)
        try:
            json.loads(text)
            self.statusBar().showMessage("✓ Geçerli JSON", 4000)
            msgbox.information(self, "JSON", "✓ Geçerli JSON.")
        except ValueError as e:
            msgbox.warning(self, "JSON", f"Geçersiz JSON:\n{e}")
            m = __import__("re").search(r"line (\d+) column (\d+)", str(e))
            if m:
                ed.setCursorPosition(int(m.group(1)) - 1, int(m.group(2)) - 1)
                ed.ensureLineVisible(int(m.group(1)) - 1)

    def hash_text(self, algo):
        ed = self.current_editor()
        if ed is None:
            return
        text, is_sel = self._target_text(ed)
        tools.show_text_result(self, f"{algo} ({'seçim' if is_sel else 'belge'})", tools.compute_hash(algo, text))

    def hash_files(self, algo):
        import hashlib
        paths, _ = QFileDialog.getOpenFileNames(self, f"{algo} için dosya seç", self.last_dir)
        if not paths:
            return
        h = {"MD5": hashlib.md5, "SHA-1": hashlib.sha1, "SHA-256": hashlib.sha256, "SHA-512": hashlib.sha512}[algo]
        lines = []
        for p in paths:
            d = h()
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    d.update(chunk)
            lines.append(f"{d.hexdigest()}  {os.path.basename(p)}")
        tools.show_text_result(self, f"{algo} — dosyalar", "\n".join(lines))

    def compare_dialog(self):
        eds = []
        seen = set()
        for e in self.all_editors():
            if self.doc_ptr(e) not in seen:
                seen.add(self.doc_ptr(e))
                eds.append(e)
        if len(eds) < 2:
            msgbox.information(self, "Karşılaştır", "Karşılaştırmak için en az iki belge açık olmalı.")
            return
        dlg = tools.CompareDialog(eds, self.current_editor(), self)
        if not dlg.exec():
            return
        a, b, side = dlg.selection()
        diff = tools.make_diff(a.file_path or a.display_name(), a.text(), b.file_path or b.display_name(), b.text())
        if not diff:
            msgbox.information(self, "Karşılaştır", "Belgeler aynı. ✓")
            return
        if side:
            self.activate_editor(a)
            if self.view_index_of(b) == self.view_index_of(a):
                self.move_to_other_view(b)
            else:
                self.activate_editor(b)
            self._mark_diff_lines(a, b)
            self.act_sync.setChecked(True)
            self._sync_offset = (0, 0)
            a.setFirstVisibleLine(0)
        out = self.new_tab(view=self.views[0])
        out.untitled_name = f"fark: {a.display_name()} ↔ {b.display_name()}"
        out.setText(diff)
        out.set_language("Diff / Patch")
        out.setModified(False)
        self._update_tab_title(out)
        if side:
            self.activate_editor(a)

    def _mark_diff_lines(self, a, b):
        import difflib
        al, bl = a.text().splitlines(), b.text().splitlines()
        sm = difflib.SequenceMatcher(None, al, bl, autojunk=False)
        for ed in (a, b):
            ed.clear_bookmarks()
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            for ln in range(i1, max(i2, i1 + 1)):
                if ln < a.lines():
                    a.markerAdd(ln, 1)
            for ln in range(j1, max(j2, j1 + 1)):
                if ln < b.lines():
                    b.markerAdd(ln, 1)
        self.statusBar().showMessage("Farklı satırlar yer imiyle işaretlendi (F2 ile gezinin).", 6000)

    def document_summary(self):
        ed = self.current_editor()
        if ed is None:
            return
        text = ed.text()
        words = len(__import__("re").findall(r"\w+", text))
        chars_no_eol = len(text.replace("\r", "").replace("\n", ""))
        chars_no_ws = len("".join(text.split()))
        paragraphs = len([p for p in __import__("re").split(r"\n\s*\n", text) if p.strip()])
        sel_c, sel_l = ed.selection_stats()
        info = [f"Dosya: {ed.file_path or ed.display_name()}"]
        if ed.file_path and os.path.exists(ed.file_path):
            st = os.stat(ed.file_path)
            created = getattr(st, "st_birthtime", st.st_ctime)
            info += [f"Oluşturulma: {datetime.datetime.fromtimestamp(created):%d.%m.%Y %H:%M:%S}",
                     f"Değiştirilme: {datetime.datetime.fromtimestamp(st.st_mtime):%d.%m.%Y %H:%M:%S}",
                     f"Diskteki boyut: {st.st_size:,} bayt".replace(",", ".")]
        info += ["",
                 f"Karakter (satır sonları hariç): {chars_no_eol:,}".replace(",", "."),
                 f"Karakter (boşluklar hariç): {chars_no_ws:,}".replace(",", "."),
                 f"Kelime: {words:,}".replace(",", "."),
                 f"Satır: {ed.lines():,}".replace(",", "."),
                 f"Paragraf: {paragraphs:,}".replace(",", "."),
                 f"Belge uzunluğu: {ed.byte_length():,} bayt".replace(",", "."),
                 f"Seçili: {sel_c} karakter, {sel_l} satır",
                 f"Kodlama: {ed.encoding}   Satır sonu: {EOL_LABELS[ed.eol]}   Dil: {ed.language}"]
        msgbox.information(self, "Belge Özeti", "\n".join(info))

    # ================================================================ makrolar
    def _macro_state(self):
        rec = self.macro_rec is not None
        self.act_rec.setEnabled(not rec)
        self.act_stop.setEnabled(rec)
        has = bool(self.current_macro)
        self.act_play.setEnabled(has and not rec)
        self.act_play_multi.setEnabled(not rec)
        self.act_save_macro.setEnabled(has and not rec)

    def macro_start(self):
        ed = self.current_editor()
        if ed is None:
            return
        self.macro_rec = QsciMacro(ed)
        self.macro_rec.startRecording()
        self.statusBar().showMessage("● Makro kaydediliyor… (durdurmak için ⌃⇧⌘S ya da araç çubuğu)", 0)
        self._macro_state()

    def macro_stop(self):
        if self.macro_rec is None:
            return
        self.macro_rec.endRecording()
        self.current_macro = self.macro_rec.save()
        self.macro_rec = None
        self.statusBar().showMessage("Makro kaydedildi." if self.current_macro else "Makro boş.", 3000)
        self._macro_state()

    def _play_macro_string(self, s, times=1, to_eof=False):
        ed = self.current_editor()
        if ed is None or not s:
            return
        m = QsciMacro(ed)
        if not m.load(s):
            msgbox.warning(self, APP_NAME, "Makro yüklenemedi.")
            return
        ed.beginUndoAction()
        try:
            if to_eof:
                for _ in range(1_000_000):
                    before = ed.current_pos()
                    m.play()
                    after = ed.current_pos()
                    if after == before or after >= ed.byte_length():
                        break
            else:
                for _ in range(times):
                    m.play()
        finally:
            ed.endUndoAction()

    def macro_play(self):
        self._play_macro_string(self.current_macro)

    def _saved_macros(self):
        try:
            return json.loads(self.cfg.get("macros") or "{}")
        except ValueError:
            return {}

    def macro_save(self):
        if not self.current_macro:
            return
        name, ok = QInputDialog.getText(self, "Makroyu Kaydet", "Makro adı:")
        if ok and name.strip():
            macros = self._saved_macros()
            macros[name.strip()] = self.current_macro
            self.cfg.set("macros", json.dumps(macros, ensure_ascii=False))

    def macro_run_multi(self):
        macros = self._saved_macros()
        dlg = tools.MacroRunDialog(list(macros), self)
        if not dlg.exec():
            return
        key = dlg.combo.currentData()
        s = macros.get(key) if key else self.current_macro
        if not s:
            msgbox.information(self, APP_NAME, "Önce bir makro kaydedin.")
            return
        self._play_macro_string(s, dlg.times.value(), dlg.rb_eof.isChecked())

    def _fill_macro_menu(self):
        m = self.macro_menu
        acts = m.actions()
        idx = acts.index(self.saved_macros_sep)
        for a in acts[idx + 1:]:
            m.removeAction(a)
        macros = self._saved_macros()
        for name, s in macros.items():
            m.addAction(name, lambda ss=s: self._play_macro_string(ss))
        if macros:
            dele = m.addMenu("Kayıtlı Makroyu Sil")
            for name in macros:
                dele.addAction(name, lambda n=name: self._delete_macro(n))
        self._macro_state()

    def _delete_macro(self, name):
        macros = self._saved_macros()
        macros.pop(name, None)
        self.cfg.set("macros", json.dumps(macros, ensure_ascii=False))

    # ================================================================ çalıştır
    def run_dialog(self):
        ed = self.current_editor()
        if ed is None:
            return
        hist = self.cfg.get("run_history")
        dlg = tools.RunDialog(hist, self)
        if not dlg.exec():
            return
        raw = dlg.cmd.currentText().strip()
        if raw:
            self._run_command(raw, dlg.to_panel.isChecked())

    def _run_command(self, raw, to_panel=True):
        ed = self.current_editor()
        hist = [h for h in self.cfg.get("run_history") if h != raw]
        hist.insert(0, raw)
        self.cfg.set("run_history", hist[:20])
        cmd = tools.expand_run_vars(raw, ed) if ed else raw
        cwd = os.path.dirname(ed.file_path) if ed and ed.file_path else self.last_dir
        if to_panel:
            self.output_panel.run(cmd, cwd)
        else:
            env = os.environ.copy()
            env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "/usr/bin:/bin")
            subprocess.Popen(cmd, shell=True, cwd=cwd, env=env)

    def _fill_run_history(self):
        self.run_history_menu.clear()
        hist = self.cfg.get("run_history")
        if not hist:
            a = self.run_history_menu.addAction("(boş)")
            a.setEnabled(False)
        for h in hist:
            self.run_history_menu.addAction(h, lambda c=h: self._run_command(c, True))

    def run_current_file(self):
        ed = self.current_editor()
        if ed is None:
            return
        if not ed.file_path or ed.isModified():
            if not self.save(ed):
                return
        cmd = tools.runner_for(ed)
        if not cmd:
            msgbox.information(self, APP_NAME, f"“{ed.language}” için tanımlı çalıştırıcı yok.\n"
                                                   "Çalıştır… (F5) ile kendi komutunuzu girebilirsiniz.")
            return
        self.output_panel.run(cmd, os.path.dirname(ed.file_path))

    def open_in_app(self, app):
        ed = self.current_editor()
        if ed is None:
            return
        if not ed.file_path or ed.isModified():
            if not self.save(ed):
                return
        args = ["open"] + (["-a", app] if app else []) + [ed.file_path]
        r = subprocess.run(args, check=False, capture_output=True, text=True)
        if r.returncode != 0:
            msgbox.warning(self, APP_NAME, f"Açılamadı: {app or 'varsayılan uygulama'}\n{r.stderr.strip()}")

    def web_search(self, base):
        ed = self.current_editor()
        if ed is None:
            return
        q = ed.current_word()
        if q:
            subprocess.run(["open", base + urllib.parse.quote(q)], check=False)

    # ================================================================ pencereler menüsü
    def _fill_windows_menu(self):
        m = self.windows_menu
        m.clear()
        m.addAction(self.doclist_panel.toggleViewAction())
        m.addAction("Ada Göre Sırala (A → Z)", lambda: self._sort_tabs(False))
        m.addAction("Ada Göre Sırala (Z → A)", lambda: self._sort_tabs(True))
        m.addAction("Yola Göre Sırala", lambda: self._sort_tabs(False, by_path=True))
        m.addSeparator()
        cur = self.current_editor()
        for i, ed in enumerate(self.all_editors()[:40]):
            label = ("● " if ed.isModified() else "") + ed.display_name()
            if self.view_index_of(ed) == 1:
                label += "   [2. görünüm]"
            a = m.addAction(self.tab_icon(ed), label, lambda e=ed: self.activate_editor(e))
            a.setCheckable(True)
            a.setChecked(ed is cur)

    def _sort_tabs(self, reverse, by_path=False):
        for v in self.views:
            eds = [v.widget(i) for i in range(v.count())]
            key = (lambda e: (not e.pinned, (e.file_path or e.display_name()).casefold())) if by_path else \
                (lambda e: (not e.pinned, e.display_name().casefold()))
            eds.sort(key=key, reverse=reverse)
            if reverse:
                eds.sort(key=lambda e: not e.pinned)
            for n, e in enumerate(eds):
                v.tabBar().moveTab(v.indexOf(e), n)

    # ================================================================ durum çubuğu
    def _update_status_if_current(self):
        if self.sender() is self.current_editor():
            self.update_status()

    def update_status(self):
        ed = self.current_editor()
        if ed is None:
            return
        lang = ed.language
        self.lbl_type.setText("Normal metin dosyası" if lang == languages.PLAIN else f"{lang} dosyası")
        line, col = ed.cursor_info()
        pos = ed.current_pos() + 1
        sel_c, sel_l = ed.selection_stats()
        nsel = ed.selection_count()
        if ed.is_rect() and (nsel > 1 or sel_c):
            l1, c1, l2, c2 = ed.rect_info()
            sel_txt = f"    Blok: {l2 - l1 + 1} satır × {c2 - c1} sütun"
        else:
            sel_txt = f"    Seç: {sel_c} | {sel_l}" if sel_c else ""
            if nsel > 1:
                sel_txt += f"  ({nsel} imleç)"
        self.lbl_pos.setText(f"Sat: {line}    Süt: {col}    Poz: {pos}{sel_txt}")
        self.lbl_len.setText(f"uzunluk: {ed.length():,}    satır: {ed.lines():,}".replace(",", "."))
        self.btn_eol.setText(EOL_LABELS[ed.eol])
        self.btn_enc.setText(ed.encoding + ("  🔒" if ed.isReadOnly() else ""))
        self.btn_ins.setText(("SÜTUN  " if self.column_mode else "") + ("OVR" if ed.overtype() else "INS"))
        if lang in self.lang_actions:
            self.lang_actions[lang].setChecked(True)
        if ed.encoding in self.enc_actions:
            self.enc_actions[ed.encoding].setChecked(True)
        self.eol_actions[ed.eol].setChecked(True)
        self.act_readonly.blockSignals(True)
        self.act_readonly.setChecked(ed.isReadOnly())
        self.act_readonly.blockSignals(False)
        self.act_monitor.blockSignals(True)
        self.act_monitor.setChecked(ed.monitoring)
        self.act_monitor.blockSignals(False)

    # ================================================================ sürükle-bırak
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        self.open_files(paths)

    # ================================================================ oturum
    def _session_paths(self):
        base = data_dir()
        return os.path.join(base, "session.json"), os.path.join(base, "backups")

    def _session_data(self, backup_dir=None):
        tabs, seen = [], {}
        cur = self.current_editor()
        for i, ed in enumerate(self.all_editors()):
            if self._is_pristine(ed):
                continue
            ptr = self.doc_ptr(ed)
            view = self.view_index_of(ed)
            if ptr in seen:
                tabs.append({"clone_of": seen[ptr], "view": view, "current": ed is cur,
                             "line": ed.getCursorPosition()[0], "first_visible": ed.firstVisibleLine()})
                continue
            seen[ptr] = len(tabs)
            line, idx = ed.getCursorPosition()
            entry = {
                "path": ed.file_path, "untitled": ed.untitled_name, "encoding": ed.encoding,
                "eol": ed.eol, "language": ed.language, "line": line, "index": idx,
                "first_visible": ed.firstVisibleLine(), "dirty": False, "backup": None,
                "current": ed is cur, "view": view, "bookmarks": ed.bookmarked_lines(),
                "pinned": ed.pinned, "readonly": ed.isReadOnly() and not ed.monitoring,
                "monitoring": ed.monitoring,
            }
            if backup_dir and (ed.isModified() or not ed.file_path):
                name = f"{i:03d}.txt"
                fd = os.open(os.path.join(backup_dir, name), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
                    f.write(ed.text())
                entry["backup"] = name
                entry["dirty"] = ed.isModified()
            tabs.append(entry)
        return {"version": 2, "tabs": tabs, "zoom": self.zoom, "last_dir": self.last_dir,
                "splitter": self.splitter.sizes()}

    def save_session(self, with_backups=True):
        session_file, backup_dir = self._session_paths()
        tmp_dir = backup_dir + ".new"
        shutil.rmtree(tmp_dir, ignore_errors=True)
        os.makedirs(tmp_dir, mode=0o700, exist_ok=True)
        os.chmod(tmp_dir, 0o700)
        data = self._session_data(tmp_dir if with_backups else None)
        shutil.rmtree(backup_dir, ignore_errors=True)
        os.replace(tmp_dir, backup_dir)
        tmp = session_file + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, session_file)

    def _autosave_session(self):
        if self.cfg.get("remember_session"):
            try:
                self.save_session()
            except OSError:
                pass

    def save_session_file(self):
        path, _ = QFileDialog.getSaveFileName(self, "Oturumu Kaydet", os.path.join(self.last_dir, "oturum.macpad.json"),
                                              "MacPad oturumu (*.json)")
        if path:
            data = self._session_data(None)
            data["tabs"] = [t for t in data["tabs"] if t.get("path") or "clone_of" in t]
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)

    def load_session_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Oturum Yükle", self.last_dir, "MacPad oturumu (*.json)")
        if path:
            self.restore_session(path, None)

    def restore_session(self, session_file=None, backup_dir="default"):
        if session_file is None:
            session_file, backup_dir = self._session_paths()
        if not os.path.exists(session_file):
            return
        try:
            with open(session_file, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return
        self.zoom = int(data.get("zoom", self.zoom))
        self.last_dir = data.get("last_dir") or self.last_dir
        created = []
        current = None
        max_untitled = 0
        for t in data.get("tabs", []):
            if "clone_of" in t:
                src = created[t["clone_of"]] if t["clone_of"] < len(created) else None
                if src is not None:
                    if self.view_index_of(src) == t.get("view", 1):
                        created.append(None)
                        continue
                    self.clone_to_other_view(src)
                    clone = self.current_editor()
                    clone.setFirstVisibleLine(int(t.get("first_visible", 0)))
                    if t.get("current"):
                        current = clone
                created.append(None)
                continue
            path = t.get("path")
            backup = t.get("backup")
            view = self.views[1 if t.get("view") == 1 else 0]
            self.set_active_view(view)
            ed = None
            if path and os.path.exists(path):
                if self.editor_for_path(path) is not None:
                    created.append(self.editor_for_path(path))
                    continue
                ed = self.open_file(path, focus=False)
                if ed is not None and self.view_of(ed) is not view:
                    self.view_of(ed).removeTab(self.view_of(ed).indexOf(ed))
                    self._add_to_view(ed, view, focus=False)
            elif path and not backup:
                created.append(None)
                continue
            if ed is None:
                cur = self.current_editor()
                ed = cur if (self._is_pristine(cur) and view.count() == 1 and view.currentWidget() is cur) \
                    else self.new_tab(focus=False, view=view)
                ed.file_path = path or None
                if not path:
                    ed.untitled_name = t.get("untitled") or ed.untitled_name
                    try:
                        max_untitled = max(max_untitled, int(ed.untitled_name.split()[-1]))
                    except (ValueError, IndexError):
                        pass
                ed.set_language(t.get("language", languages.PLAIN))
            if backup and backup_dir:
                bpath = os.path.join(backup_dir, backup)
                if os.path.exists(bpath):
                    with open(bpath, encoding="utf-8", newline="") as f:
                        content = f.read()
                    if path and os.path.exists(path) and t.get("dirty"):
                        if content != ed.text():
                            ed.selectAll()
                            ed.replaceSelectedText(content)
                    else:
                        ed.load_text(content)
                        if t.get("dirty") or path:
                            ed.mark_dirty()
            if t.get("encoding") in ENCODINGS:
                ed.encoding = t["encoding"]
            if t.get("eol") in (EOL_LF, EOL_CRLF, EOL_CR):
                ed.set_eol(t["eol"])
            if t.get("language") in languages.LANGUAGES and t.get("language") != ed.language:
                ed.set_language(t["language"])
            ed.zoomTo(self.zoom)
            ed.set_bookmarks(t.get("bookmarks", []))
            ed.pinned = bool(t.get("pinned"))
            if t.get("readonly"):
                ed.setReadOnly(True)
            if t.get("monitoring") and ed.file_path:
                ed.monitoring = True
                ed.setReadOnly(True)
            line = min(int(t.get("line", 0)), ed.lines() - 1)
            ed.setCursorPosition(line, min(int(t.get("index", 0)), len(ed.text(line))))
            ed.setFirstVisibleLine(int(t.get("first_visible", 0)))
            if ed.pinned:
                self._move_pinned_front(self.view_of(ed))
            self._update_tab_title(ed)
            created.append(ed)
            if t.get("current"):
                current = ed
        Editor._untitled_counter = max(Editor._untitled_counter, max_untitled)
        sizes = data.get("splitter")
        if sizes and self.views[1].count():
            self.splitter.setSizes(sizes)
        if current is not None:
            self.activate_editor(current)
        else:
            self.set_active_view(self.views[0])
        self._after_view_change()

    def closeEvent(self, e):
        if self._find_dialog is not None:
            self._find_dialog._stop_fif()
        if self.macro_rec is not None:
            self.macro_stop()
        if self.cfg.get("remember_session"):
            try:
                self.save_session(with_backups=True)
            except OSError as ex:
                r = msgbox.warning(self, APP_NAME, f"Oturum kaydedilemedi:\n{ex}\n\nYine de çıkılsın mı?",
                                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                if r != QMessageBox.StandardButton.Yes:
                    e.ignore()
                    return
        else:
            for ed in self.all_editors():
                if not self.maybe_save(ed):
                    e.ignore()
                    return
            try:
                self.save_session(with_backups=False)
            except OSError:
                pass
        self.output_panel.stop()
        self.cfg._s.setValue("geometry", self.saveGeometry())
        self.cfg._s.setValue("window_state", self.saveState())
        self.cfg.sync()
        e.accept()

    # ================================================================ yardım
    def about(self):
        QMessageBox.about(
            self, f"{APP_NAME} Hakkında",
            f"<h3>{APP_NAME} {APP_VERSION}</h3>"
            "<p>macOS için Notepad++ tarzı, gelişmiş metin/kod editörü.</p>"
            "<p>Scintilla motoru (QScintilla) + PyQt6 ile geliştirildi.</p>")

    def plugin_help(self):
        msgbox.information(
            self, "Eklenti Yazma",
            "Eklenti klasörüne (Eklentiler → Eklenti Klasörünü Aç) bir .py dosyası koyun:\n\n"
            "PLUGIN_NAME = \"Eklentim\"\n\n"
            "def register(api):\n"
            "    api.add_command(\"Komut\", lambda: api.insert(\"Merhaba\"), \"Ctrl+Alt+H\")\n\n"
            "API: text(), set_text(), selected_text(), replace_selection(), insert(),\n"
            "file_path(), new_document(), open_file(), message(), status(), editor()\n\n"
            "Ardından: Eklentiler → Eklentileri Yeniden Yükle.\n"
            "Örnek: ornek_eklenti.py")

    def show_shortcuts(self):
        rows = []
        for key in sorted(self.registry, key=str.casefold):
            a = self.registry[key]
            sc = a.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            if sc:
                rows.append((sc, key.replace("/", " › ")))
        tools.show_text_result(self, "Klavye Kısayolları",
                               "\n".join(f"{k:<16} {v}" for k, v in rows))
