"""QScintilla tabanlı editör bileşeni."""
import os
import re

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.Qsci import QsciScintilla, QsciScintillaBase as SB

from . import languages, themes
from .textio import EOL_LF, EOL_CRLF, EOL_CR, DEFAULT_ENCODING

IND_SMART = 8    # akıllı vurgulama
IND_MARK = 9     # "Tümünü işaretle"
IND_INC = 10     # artımlı arama
MARK_BOOKMARK = 1
MARGIN_NUM, MARGIN_BOOK, MARGIN_FOLD, MARGIN_PAD = 0, 1, 2, 3


def _sci(name, default):
    return getattr(SB, name, default)


SCI_SELECTIONISRECTANGLE = _sci("SCI_SELECTIONISRECTANGLE", 2372)
SCI_SETRECTANGULARSELECTIONCARET = _sci("SCI_SETRECTANGULARSELECTIONCARET", 2588)
SCI_GETRECTANGULARSELECTIONCARET = _sci("SCI_GETRECTANGULARSELECTIONCARET", 2589)
SCI_SETRECTANGULARSELECTIONANCHOR = _sci("SCI_SETRECTANGULARSELECTIONANCHOR", 2590)
SCI_GETRECTANGULARSELECTIONANCHOR = _sci("SCI_GETRECTANGULARSELECTIONANCHOR", 2591)
SCI_SETRECTANGULARSELECTIONCARETVIRTUALSPACE = _sci("SCI_SETRECTANGULARSELECTIONCARETVIRTUALSPACE", 2592)
SCI_GETRECTANGULARSELECTIONCARETVIRTUALSPACE = _sci("SCI_GETRECTANGULARSELECTIONCARETVIRTUALSPACE", 2593)
SCI_SETRECTANGULARSELECTIONANCHORVIRTUALSPACE = _sci("SCI_SETRECTANGULARSELECTIONANCHORVIRTUALSPACE", 2594)
SCI_GETRECTANGULARSELECTIONANCHORVIRTUALSPACE = _sci("SCI_GETRECTANGULARSELECTIONANCHORVIRTUALSPACE", 2595)
RECT_COMMANDS = {
    "down": _sci("SCI_LINEDOWNRECTEXTEND", 2426), "up": _sci("SCI_LINEUPRECTEXTEND", 2427),
    "left": _sci("SCI_CHARLEFTRECTEXTEND", 2428), "right": _sci("SCI_CHARRIGHTRECTEXTEND", 2429),
    "home": _sci("SCI_VCHOMERECTEXTEND", 2431), "end": _sci("SCI_LINEENDRECTEXTEND", 2432),
    "pageup": _sci("SCI_PAGEUPRECTEXTEND", 2433), "pagedown": _sci("SCI_PAGEDOWNRECTEXTEND", 2434),
}
FOLD_STYLES = ["Ok", "Kutu ağacı", "Daire ağacı", "Artı / Eksi"]

PAIRS = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'", "`": "`"}
CLOSERS = set(")]}\"'`")


def iter_byte_spans(text: str, regex):
    """Python regex eşleşmelerini Scintilla bayt konumlarına (UTF-8) çevirir."""
    last_char, last_byte = 0, 0
    for m in regex.finditer(text):
        s, e = m.start(), m.end()
        if s == e:
            continue
        start_b = last_byte + len(text[last_char:s].encode("utf-8"))
        end_b = start_b + len(text[s:e].encode("utf-8"))
        last_char, last_byte = e, end_b
        yield start_b, end_b - start_b


def build_regex(pattern, regex=False, case=False, whole=False):
    pat = pattern if regex else re.escape(pattern)
    if whole:
        pat = r"(?<!\w)(?:" + pat + r")(?!\w)"
    flags = re.MULTILINE
    if not case:
        flags |= re.IGNORECASE
    return re.compile(pat, flags)


class Editor(QsciScintilla):
    statusChanged = pyqtSignal()
    titleChanged = pyqtSignal()
    filesDropped = pyqtSignal(list)
    focused = pyqtSignal()

    _untitled_counter = 0

    def __init__(self, cfg, parent=None, share_from=None):
        super().__init__(parent)
        self.cfg = cfg
        self.file_path = None
        self.encoding = cfg.get("default_encoding") or DEFAULT_ENCODING
        self.eol = cfg.get("default_eol") or EOL_LF
        self.language = languages.PLAIN
        self.disk_mtime = None
        self.pinned = False
        self.monitoring = False
        self.column_mode = False
        self._rect_drag = None
        self._force_dirty = False
        if share_from is None:
            Editor._untitled_counter += 1
            self.untitled_name = f"yeni {Editor._untitled_counter}"
        else:
            self.untitled_name = share_from.untitled_name

        self.setUtf8(True)
        if share_from is not None:
            self.setDocument(share_from.document())
            self.file_path = share_from.file_path
            self.encoding = share_from.encoding
            self.eol = share_from.eol
            self.language = share_from.language
            self.disk_mtime = share_from.disk_mtime
        self._setup_base()
        self.apply_settings()
        if share_from is None:
            self.set_eol(self.eol)
            lang = cfg.get("default_language")
            if lang in languages.LANGUAGES and lang != languages.PLAIN:
                self.set_language(lang)

        self._smart_timer = QTimer(self)
        self._smart_timer.setSingleShot(True)
        self._smart_timer.setInterval(180)
        self._smart_timer.timeout.connect(self._update_smart_highlight)

        self.cursorPositionChanged.connect(lambda *_: self.statusChanged.emit())
        self.selectionChanged.connect(self._on_selection_changed)
        self.textChanged.connect(self._on_text_changed)
        self.modificationChanged.connect(lambda *_: self.titleChanged.emit())
        self.marginClicked.connect(self._on_margin_clicked)

    # ------------------------------------------------------------ kurulum
    def _setup_base(self):
        self.setMarginType(MARGIN_NUM, QsciScintilla.MarginType.NumberMargin)
        self.setMarginLineNumbers(MARGIN_NUM, True)
        self.setMarginType(MARGIN_BOOK, QsciScintilla.MarginType.SymbolMargin)
        self.setMarginSensitivity(MARGIN_BOOK, True)
        self.setMarginSensitivity(MARGIN_NUM, False)
        self.markerDefine(QsciScintilla.MarkerSymbol.Circle, MARK_BOOKMARK)
        self.setMarginMarkerMask(MARGIN_BOOK, 1 << MARK_BOOKMARK)
        self.setMarginMarkerMask(MARGIN_NUM, 0)
        self.setMarginType(MARGIN_PAD, QsciScintilla.MarginType.SymbolMarginDefaultBackgroundColor)
        self.setMarginMarkerMask(MARGIN_PAD, 0)
        self.setMarginWidth(MARGIN_PAD, 8)
        self.SendScintilla(SB.SCI_SETMARGINLEFT, 0, 4)
        self.setBraceMatching(QsciScintilla.BraceMatch.SloppyBraceMatch)
        self.setAutoIndent(True)
        self.setBackspaceUnindents(True)
        self.setScrollWidthTracking(True)
        self.setScrollWidth(1)
        self.setAutoCompletionCaseSensitivity(False)
        self.setAutoCompletionReplaceWord(False)
        self.setAutoCompletionUseSingle(QsciScintilla.AutoCompletionUseSingle.AcusNever)
        self.SendScintilla(SB.SCI_SETMULTIPLESELECTION, 1)
        self.SendScintilla(SB.SCI_SETADDITIONALSELECTIONTYPING, 1)
        self.SendScintilla(SB.SCI_SETMULTIPASTE, 1)
        self.SendScintilla(SB.SCI_SETVIRTUALSPACEOPTIONS, 1)
        self.indicatorDefine(QsciScintilla.IndicatorStyle.StraightBoxIndicator, IND_SMART)
        self.indicatorDefine(QsciScintilla.IndicatorStyle.FullBoxIndicator, IND_MARK)
        self.indicatorDefine(QsciScintilla.IndicatorStyle.FullBoxIndicator, IND_INC)
        for ind, a in ((IND_SMART, 90), (IND_MARK, 110), (IND_INC, 120)):
            self.SendScintilla(SB.SCI_INDICSETALPHA, ind, a)
            self.SendScintilla(SB.SCI_INDICSETUNDER, ind, 1)
        self.SendScintilla(SB.SCI_INDICSETOUTLINEALPHA, IND_SMART, 200)

    def apply_settings(self):
        c = self.cfg
        self.setTabWidth(c.get("tab_width"))
        self.setIndentationsUseTabs(c.get("use_tabs"))
        self.setIndentationGuides(c.get("indent_guides"))
        self.setWrapMode(QsciScintilla.WrapMode.WrapWord if c.get("wrap") else QsciScintilla.WrapMode.WrapNone)
        self.setWrapVisualFlags(QsciScintilla.WrapVisualFlag.WrapFlagByText)
        self.setWhitespaceVisibility(QsciScintilla.WhitespaceVisibility.WsVisible if c.get("show_ws")
                                     else QsciScintilla.WhitespaceVisibility.WsInvisible)
        self.setEolVisibility(c.get("show_eol"))
        self.setCaretLineVisible(c.get("caret_line"))
        self.setCaretWidth(max(1, min(4, c.get("caret_width"))))
        if c.get("autocomplete"):
            self.setAutoCompletionSource(QsciScintilla.AutoCompletionSource.AcsAll)
            self.setAutoCompletionThreshold(max(1, c.get("ac_threshold")))
        else:
            self.setAutoCompletionSource(QsciScintilla.AutoCompletionSource.AcsNone)
        edge = c.get("edge_column")
        if edge > 0:
            self.setEdgeMode(QsciScintilla.EdgeMode.EdgeLine)
            self.setEdgeColumn(edge)
        else:
            self.setEdgeMode(QsciScintilla.EdgeMode.EdgeNone)
        self.setMarginWidth(MARGIN_BOOK, 16 if c.get("bookmark_margin") else 0)
        if c.get("fold_margin"):
            fs = c.get("fold_style")
            qstyle = {"Kutu ağacı": QsciScintilla.FoldStyle.BoxedTreeFoldStyle,
                      "Daire ağacı": QsciScintilla.FoldStyle.CircledTreeFoldStyle,
                      "Artı / Eksi": QsciScintilla.FoldStyle.BoxedFoldStyle}.get(
                fs, QsciScintilla.FoldStyle.PlainFoldStyle)
            self.setFolding(qstyle, MARGIN_FOLD)
            if fs not in FOLD_STYLES[1:]:
                # modern ok işaretleri: ▸ kapalı, ▾ açık
                for num, sym in ((31, 6), (30, 2), (29, 5), (28, 5), (27, 5), (26, 6), (25, 2)):
                    self.SendScintilla(SB.SCI_MARKERDEFINE, num, sym)
            self.setMarginWidth(MARGIN_FOLD, 16)
        else:
            self.setFolding(QsciScintilla.FoldStyle.NoFoldStyle, MARGIN_FOLD)
        self.set_language(self.language)
        if not c.get("smart_highlight"):
            self._clear_indicator(IND_SMART)

    def base_font(self):
        f = QFont(self.cfg.get("font_family"), self.cfg.get("font_size"))
        f.setStyleHint(QFont.StyleHint.Monospace)
        f.setFixedPitch(True)
        return f

    def theme_name(self):
        name = self.cfg.get("theme")
        return name if name in themes.THEMES else themes.DEFAULT_THEME

    def theme(self):
        return themes.theme(self.theme_name())

    def set_language(self, name):
        if name not in languages.LANGUAGES:
            name = languages.PLAIN
        self.language = name
        t = self.theme()
        use_lexer_colors = self.theme_name() == themes.LEXER_DEFAULT
        font = self.base_font()
        paper, text = QColor(t["paper"]), QColor(t["text"])

        lexer = languages.make_lexer(name, self)
        if lexer is not None:
            lexer.setDefaultFont(font)
            lexer.setDefaultPaper(paper)
            lexer.setDefaultColor(text)
            for style in range(128):
                desc = lexer.description(style)
                if not desc:
                    continue
                f = lexer.font(style)
                f.setFamily(font.family())
                f.setPointSize(font.pointSize())
                lexer.setPaper(paper, style)
                lexer.setEolFill(False, style)
                if not use_lexer_colors:
                    cat = themes.classify(desc)
                    lexer.setColor(QColor(t["cats"].get(cat) or t["text"]), style)
                    f.setBold(cat == "keyword" and t["bold_kw"])
                    f.setItalic(cat == "comment" and t["italic_cm"])
                lexer.setFont(f, style)
            self.setLexer(lexer)
        else:
            self.setLexer(None)
            self.setFont(font)
            self.setPaper(paper)
            self.setColor(text)
        self._apply_chrome(t, font)
        self.statusChanged.emit()

    def _apply_chrome(self, t, font):
        mfont = QFont(font)
        mfont.setPointSize(max(9, font.pointSize() - 1))
        self.setMarginsFont(mfont)
        self.setMarginsBackgroundColor(QColor(t["margin_bg"]))
        self.setMarginsForegroundColor(QColor(t["margin_fg"]))
        self.setFoldMarginColors(QColor(t["margin_bg"]), QColor(t["margin_bg"]))
        self.setCaretLineBackgroundColor(QColor(t["caret_line"]))
        self.setCaretForegroundColor(QColor(t["caret"]))
        self.setSelectionBackgroundColor(QColor(t["selection"]))
        self.resetSelectionForegroundColor()
        self.setMatchedBraceBackgroundColor(QColor(t["brace_bg"]))
        self.setMatchedBraceForegroundColor(QColor(t["brace_fg"]))
        self.setUnmatchedBraceForegroundColor(QColor("#FF5252"))
        self.setIndentationGuidesForegroundColor(QColor(t["guide"]))
        self.setIndentationGuidesBackgroundColor(QColor(t["paper"]))
        self.setWhitespaceForegroundColor(QColor(t["ws"]))
        self.setEdgeColor(QColor(t["edge"]))
        self.setIndicatorForegroundColor(QColor(t["smart"]), IND_SMART)
        self.setIndicatorForegroundColor(QColor(t["mark"]), IND_MARK)
        self.setIndicatorForegroundColor(QColor("#FFEB3B"), IND_INC)
        self.setMarkerBackgroundColor(QColor(t["bookmark"]), MARK_BOOKMARK)
        self.setMarkerForegroundColor(QColor("#1F4E8C"), MARK_BOOKMARK)
        arrows = self.cfg.get("fold_style") not in FOLD_STYLES[1:]
        for m in range(25, 32):
            self.SendScintilla(SB.SCI_MARKERSETBACK, m, QColor(t["margin_fg"]))
            self.SendScintilla(SB.SCI_MARKERSETFORE, m, QColor(t["margin_fg"] if arrows else t["margin_bg"]))
        self._update_margin_width()

    # ------------------------------------------------------------ durum
    def display_name(self):
        return os.path.basename(self.file_path) if self.file_path else self.untitled_name

    def _on_text_changed(self):
        self._update_margin_width()
        self.statusChanged.emit()

    def _update_margin_width(self):
        digits = max(3, len(str(self.lines())))
        self.setMarginWidth(MARGIN_NUM, "0" * (digits + 1))

    def isModified(self):
        return self._force_dirty or super().isModified()

    def setModified(self, m):
        if not m:
            self._force_dirty = False
            super().setModified(False)
        else:
            self.mark_dirty()
        self.titleChanged.emit()

    def mark_dirty(self):
        if not self._force_dirty:
            self._force_dirty = True
            self.titleChanged.emit()

    def set_eol(self, eol, convert=False):
        mode = {EOL_LF: QsciScintilla.EolMode.EolUnix,
                EOL_CRLF: QsciScintilla.EolMode.EolWindows,
                EOL_CR: QsciScintilla.EolMode.EolMac}.get(eol, QsciScintilla.EolMode.EolUnix)
        self.eol = eol if eol in (EOL_LF, EOL_CRLF, EOL_CR) else EOL_LF
        self.setEolMode(mode)
        if convert:
            self.convertEols(mode)
        self.statusChanged.emit()

    def load_text(self, text, keep_undo=False):
        self.setText(text)
        if not keep_undo:
            self.SendScintilla(SB.SCI_EMPTYUNDOBUFFER)
        self.setModified(False)
        self._update_margin_width()

    def cursor_info(self):
        line, col = self.getCursorPosition()
        return line + 1, col + 1

    def byte_length(self):
        return self.SendScintilla(SB.SCI_GETLENGTH)

    def current_pos(self):
        return self.SendScintilla(SB.SCI_GETCURRENTPOS)

    def overtype(self):
        return bool(self.SendScintilla(SB.SCI_GETOVERTYPE))

    def toggle_overtype(self):
        self.SendScintilla(SB.SCI_SETOVERTYPE, 0 if self.overtype() else 1)
        self.statusChanged.emit()

    def selection_count(self):
        return self.SendScintilla(SB.SCI_GETSELECTIONS)

    def is_rect(self):
        return bool(self.SendScintilla(SCI_SELECTIONISRECTANGLE)) and \
            (self.selection_count() > 1 or self.hasSelectedText())

    def rect_info(self):
        """Dikdörtgen seçim: (satır1, sütun1, satır2, sütun2) görsel sütunlarla."""
        a = self.SendScintilla(SCI_GETRECTANGULARSELECTIONANCHOR)
        c = self.SendScintilla(SCI_GETRECTANGULARSELECTIONCARET)
        av = self.SendScintilla(SCI_GETRECTANGULARSELECTIONANCHORVIRTUALSPACE)
        cv = self.SendScintilla(SCI_GETRECTANGULARSELECTIONCARETVIRTUALSPACE)
        la = self.SendScintilla(SB.SCI_LINEFROMPOSITION, a)
        lc = self.SendScintilla(SB.SCI_LINEFROMPOSITION, c)
        ca = self.SendScintilla(SB.SCI_GETCOLUMN, a) + av
        cc = self.SendScintilla(SB.SCI_GETCOLUMN, c) + cv
        return min(la, lc), min(ca, cc), max(la, lc), max(ca, cc)

    def selection_stats(self):
        """(seçili karakter, seçili satır)"""
        if not self.hasSelectedText():
            return 0, 0
        txt = self.selectedText()
        l1, _, l2, i2 = self.getSelection()
        lines = l2 - l1 + (0 if i2 == 0 and l2 > l1 else 1)
        return len(txt), lines

    def current_word(self):
        if self.hasSelectedText():
            return self.selectedText()
        line, idx = self.getCursorPosition()
        return self.wordAtLineIndex(line, idx)

    # ------------------------------------------------------------ vurgulama
    def _on_selection_changed(self):
        self.statusChanged.emit()
        if self.cfg.get("smart_highlight"):
            self._smart_timer.start()

    def _clear_indicator(self, ind):
        self.SendScintilla(SB.SCI_SETINDICATORCURRENT, ind)
        self.SendScintilla(SB.SCI_INDICATORCLEARRANGE, 0, self.byte_length())

    def _fill_indicator(self, ind, spans):
        self.SendScintilla(SB.SCI_SETINDICATORCURRENT, ind)
        out = []
        for start, length in spans:
            self.SendScintilla(SB.SCI_INDICATORFILLRANGE, start, length)
            out.append(start)
        return out

    def _update_smart_highlight(self):
        self._clear_indicator(IND_SMART)
        sel = self.selectedText()
        if not sel or len(sel) > 200 or not re.fullmatch(r"\w+", sel):
            return
        if self.byte_length() > 5 * 1024 * 1024:
            return
        rx = build_regex(sel, case=self.cfg.get("smart_match_case"), whole=True)
        self._fill_indicator(IND_SMART, iter_byte_spans(self.text(), rx))

    def mark_all(self, rx, bookmark=False):
        self._clear_indicator(IND_MARK)
        starts = self._fill_indicator(IND_MARK, iter_byte_spans(self.text(), rx))
        if bookmark:
            for pos in starts:
                line = self.SendScintilla(SB.SCI_LINEFROMPOSITION, pos)
                if not self.markersAtLine(line) & (1 << MARK_BOOKMARK):
                    self.markerAdd(line, MARK_BOOKMARK)
        return len(starts)

    def clear_marks(self):
        self._clear_indicator(IND_MARK)

    def highlight_incremental(self, rx):
        self._clear_indicator(IND_INC)
        if rx is None:
            return 0
        return len(self._fill_indicator(IND_INC, iter_byte_spans(self.text(), rx)))

    # ------------------------------------------------------------ yer imleri
    def _on_margin_clicked(self, margin, line, _mods):
        if margin in (MARGIN_BOOK, MARGIN_NUM):
            self.toggle_bookmark(line)

    def toggle_bookmark(self, line=None):
        if line is None:
            line, _ = self.getCursorPosition()
        if self.markersAtLine(line) & (1 << MARK_BOOKMARK):
            self.markerDelete(line, MARK_BOOKMARK)
        else:
            self.markerAdd(line, MARK_BOOKMARK)

    def bookmarked_lines(self):
        out, line = [], 0
        while True:
            line = self.markerFindNext(line, 1 << MARK_BOOKMARK)
            if line < 0:
                break
            out.append(line)
            line += 1
        return out

    def set_bookmarks(self, lines):
        for ln in lines:
            if 0 <= ln < self.lines():
                self.markerAdd(ln, MARK_BOOKMARK)

    def goto_bookmark(self, forward=True):
        line, _ = self.getCursorPosition()
        mask = 1 << MARK_BOOKMARK
        if forward:
            nxt = self.markerFindNext(line + 1, mask)
            if nxt < 0:
                nxt = self.markerFindNext(0, mask)
        else:
            nxt = self.markerFindPrevious(line - 1, mask) if line > 0 else -1
            if nxt < 0:
                nxt = self.markerFindPrevious(self.lines() - 1, mask)
        if nxt >= 0:
            self.goto_line(nxt + 1)
            return True
        return False

    def clear_bookmarks(self):
        self.markerDeleteAll(MARK_BOOKMARK)

    def inverse_bookmarks(self):
        marked = set(self.bookmarked_lines())
        self.clear_bookmarks()
        for ln in range(self.lines()):
            if ln not in marked:
                self.markerAdd(ln, MARK_BOOKMARK)

    def bookmarked_text(self):
        return "".join(self.text(ln) for ln in self.bookmarked_lines())

    def remove_lines(self, keep_bookmarked):
        marked = set(self.bookmarked_lines())
        lines = [self.text(i) for i in range(self.lines())]
        keep = [l for i, l in enumerate(lines) if (i in marked) == keep_bookmarked]
        self.beginUndoAction()
        self.selectAll()
        self.replaceSelectedText("".join(keep))
        self.endUndoAction()

    # ------------------------------------------------------------ satır işlemleri
    def _selected_line_range(self):
        if self.hasSelectedText():
            l1, i1, l2, i2 = self.getSelection()
            if i2 == 0 and l2 > l1:
                l2 -= 1
            return l1, l2
        line, _ = self.getCursorPosition()
        return line, line

    def _eol_str(self):
        return {EOL_LF: "\n", EOL_CRLF: "\r\n", EOL_CR: "\r"}[self.eol]

    def _replace_lines(self, l1, l2, new_lines, reselect=True):
        eol = self._eol_str()
        end_line_text = self.text(l2)
        has_eol = end_line_text.endswith(("\n", "\r"))
        self.beginUndoAction()
        if has_eol:
            self.setSelection(l1, 0, l2 + 1, 0)
            self.replaceSelectedText(eol.join(new_lines) + (eol if new_lines else ""))
        else:
            self.setSelection(l1, 0, l2, len(end_line_text))
            self.replaceSelectedText(eol.join(new_lines))
        self.endUndoAction()
        if reselect and new_lines:
            nl2 = l1 + len(new_lines) - 1
            self.setSelection(l1, 0, nl2, len(new_lines[-1]))

    def _whole_or_selection(self):
        l1, l2 = self._selected_line_range()
        if l1 == l2:
            l1, l2 = 0, self.lines() - 1
            if l2 > 0 and self.text(l2) == "":
                l2 -= 1
        return l1, l2

    def _lines_text(self, l1, l2):
        return [self.text(i).rstrip("\r\n") for i in range(l1, l2 + 1)]

    def transform_lines(self, func, whole_if_no_selection=True):
        l1, l2 = self._whole_or_selection() if whole_if_no_selection else self._selected_line_range()
        lines = self._lines_text(l1, l2)
        new = func(lines)
        if new != lines:
            self._replace_lines(l1, l2, new)

    def sort_lines(self, reverse=False, key="alpha"):
        if key == "length":
            k = len
        elif key == "numeric":
            def k(s):
                m = re.match(r"\s*(-?\d+(?:[.,]\d+)?)", s)
                return float(m.group(1).replace(",", ".")) if m else float("inf")
        else:
            k = str.casefold
        self.transform_lines(lambda ls: sorted(ls, key=k, reverse=reverse))

    def remove_duplicate_lines(self):
        def f(ls):
            seen, out = set(), []
            for s in ls:
                if s not in seen:
                    seen.add(s)
                    out.append(s)
            return out
        self.transform_lines(f)

    def remove_empty_lines(self, whitespace_too=True):
        self.transform_lines(lambda ls: [s for s in ls if (s.strip() if whitespace_too else s)])

    def reverse_lines(self):
        self.transform_lines(lambda ls: ls[::-1])

    def shuffle_lines(self):
        import random
        self.transform_lines(lambda ls: random.sample(ls, len(ls)))

    def trim_trailing(self):
        self._trim(lambda s: s.rstrip(" \t"))

    def trim_leading(self):
        self._trim(lambda s: s.lstrip(" \t"))

    def _trim(self, fn):
        l1, l2 = 0, self.lines() - 1
        lines = self._lines_text(l1, l2)
        new = [fn(s) for s in lines]
        if new != lines:
            line, col = self.getCursorPosition()
            first = self.firstVisibleLine()
            self._replace_lines(l1, l2, new, reselect=False)
            line = min(line, self.lines() - 1)
            self.setCursorPosition(line, min(col, len(self.text(line).rstrip("\r\n"))))
            self.setFirstVisibleLine(first)

    def eol_to_space(self):
        l1, l2 = self._whole_or_selection()
        lines = self._lines_text(l1, l2)
        self._replace_lines(l1, l2, [" ".join(lines)])

    def tabs_to_spaces(self):
        w = self.tabWidth()
        self._trim(lambda s: s.expandtabs(w))

    def leading_spaces_to_tabs(self):
        w = self.tabWidth()

        def fn(s):
            stripped = s.lstrip(" \t")
            indent = len(s[: len(s) - len(stripped)].expandtabs(w))
            return "\t" * (indent // w) + " " * (indent % w) + stripped
        self._trim(fn)

    def join_lines(self):
        l1, l2 = self._selected_line_range()
        if l1 == l2:
            if l2 + 1 >= self.lines():
                return
            l2 += 1
        lines = self._lines_text(l1, l2)
        joined = lines[0].rstrip() + "".join(" " + s.strip() for s in lines[1:] if s.strip())
        self._replace_lines(l1, l2, [joined])

    def split_lines(self, width=None):
        width = width or (self.cfg.get("edge_column") or 80)
        import textwrap

        def f(ls):
            out = []
            for s in ls:
                out.extend(textwrap.wrap(s, width) or [""])
            return out
        self.transform_lines(f, whole_if_no_selection=False)

    def change_case(self, mode):
        if not self.hasSelectedText():
            self.SendScintilla(SB.SCI_WORDLEFT)
            self.SendScintilla(SB.SCI_WORDRIGHTENDEXTEND)
        txt = self.selectedText()
        if not txt:
            return
        tr = self.cfg.get("turkish_case")
        if mode == "upper":
            new = txt.replace("i", "İ").upper() if tr else txt.upper()
        elif mode == "lower":
            new = txt.replace("I", "ı").replace("İ", "i").lower() if tr else txt.lower()
        elif mode == "title":
            def cap(w):
                if not w:
                    return w
                first = w[0]
                if tr and first == "i":
                    first = "İ"
                rest = w[1:]
                if tr:
                    rest = rest.replace("I", "ı").replace("İ", "i")
                return first.upper() + rest.lower()
            new = re.sub(r"\w+", lambda m: cap(m.group(0)), txt)
        elif mode == "sentence":
            low = txt.replace("I", "ı").replace("İ", "i").lower() if tr else txt.lower()
            new = re.sub(r"(^\s*\w|[.!?]\s+\w)", lambda m: m.group(0).upper(), low)
        else:
            new = txt.swapcase()
        l1, i1, _, _ = self.getSelection()
        self.replaceSelectedText(new)
        l2, i2 = self.getCursorPosition()
        self.setSelection(l1, i1, l2, i2)

    def toggle_comment(self, force_block=False):
        line_tok, block = languages.comment_tokens(self.language)
        if force_block and block and self.hasSelectedText():
            b0, b1 = block
            sel = self.selectedText()
            st = sel.strip()
            if st.startswith(b0) and st.endswith(b1):
                lead = sel[: len(sel) - len(sel.lstrip())]
                trail = sel[len(sel.rstrip()):]
                new = lead + st[len(b0):len(st) - len(b1)].strip() + trail
            else:
                new = f"{b0} {sel} {b1}"
            self.replaceSelectedText(new)
            return
        l1, l2 = self._selected_line_range()
        lines = self._lines_text(l1, l2)
        non_empty = [s for s in lines if s.strip()]
        if not non_empty:
            return
        if line_tok:
            tok = line_tok
            core = tok.rstrip()
            all_commented = all(s.lstrip().startswith(core) for s in non_empty)
            out = []
            if all_commented:
                for s in lines:
                    idx = s.find(core)
                    if idx >= 0 and s[:idx].strip() == "":
                        rest = s[idx + len(core):]
                        if rest.startswith(" "):
                            rest = rest[1:]
                        s = s[:idx] + rest
                    out.append(s)
            else:
                indent = min(len(s) - len(s.lstrip()) for s in non_empty)
                sp = "" if tok.endswith(" ") else " "
                out = [s[:indent] + tok + sp + s[indent:] if s.strip() else s for s in lines]
            self._replace_lines(l1, l2, out)
        elif block:
            b0, b1 = block
            out = []
            for s in lines:
                st = s.strip()
                lead = s[: len(s) - len(s.lstrip())]
                if st.startswith(b0) and st.endswith(b1):
                    out.append(lead + st[len(b0):len(st) - len(b1)].strip())
                elif st:
                    out.append(lead + f"{b0} {st} {b1}")
                else:
                    out.append(s)
            self._replace_lines(l1, l2, out)

    def duplicate_line(self):
        if self.hasSelectedText():
            self.SendScintilla(SB.SCI_SELECTIONDUPLICATE)
        else:
            self.SendScintilla(SB.SCI_LINEDUPLICATE)

    def delete_line(self):
        self.SendScintilla(SB.SCI_LINEDELETE)

    def move_lines(self, up=True):
        self.SendScintilla(SB.SCI_MOVESELECTEDLINESUP if up else SB.SCI_MOVESELECTEDLINESDOWN)

    def goto_line(self, line):
        line = max(1, min(line, self.lines())) - 1
        self.ensureLineVisible(line)
        self.setCursorPosition(line, 0)
        self.SendScintilla(SB.SCI_VERTICALCENTRECARET)
        self.setFocus()

    def column_insert(self, values):
        """values: satır başına eklenecek metin listesi üreten fonksiyon(n) -> list[str]"""
        if self.is_rect():
            l1, col, l2, _ = self.rect_info()
        elif self.hasSelectedText():
            l1, i1, l2, i2 = self.getSelection()
            col = min(i1, i2) if l1 != l2 else i1
        else:
            l1, col = self.getCursorPosition()
            l2 = self.lines() - 1
            if l2 > l1 and self.text(l2) == "":
                l2 -= 1
        lines = self._lines_text(l1, l2)
        vals = values(len(lines))
        out = []
        for s, v in zip(lines, vals):
            if len(s) < col:
                s = s + " " * (col - len(s))
            out.append(s[:col] + v + s[col:])
        self._replace_lines(l1, l2, out, reselect=False)
        self.setCursorPosition(l1, col)

    # ------------------------------------------------------------ olaylar
    def _char_at(self, pos):
        if pos < 0 or pos >= self.byte_length():
            return ""
        c = self.SendScintilla(SB.SCI_GETCHARAT, pos)
        return chr(c & 0xFF) if (c & 0xFF) < 128 else "\x80"

    def keyPressEvent(self, e):
        key = e.key()
        if key == Qt.Key.Key_Escape and self.selection_count() > 1:
            line, idx = self.getCursorPosition()
            self.setCursorPosition(line, idx)
            return
        if key == Qt.Key.Key_Insert:
            self.toggle_overtype()
            return
        mods = e.modifiers()
        if self.column_mode and mods & Qt.KeyboardModifier.ShiftModifier:
            m = {Qt.Key.Key_Down: "down", Qt.Key.Key_Up: "up", Qt.Key.Key_Left: "left",
                 Qt.Key.Key_Right: "right", Qt.Key.Key_Home: "home", Qt.Key.Key_End: "end",
                 Qt.Key.Key_PageUp: "pageup", Qt.Key.Key_PageDown: "pagedown"}.get(key)
            if m:
                self.rect_command(m)
                return
        plain = not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier))
        if self.cfg.get("auto_close") and plain and self.selection_count() == 1 \
                and not self.isReadOnly() and not self.isListActive():
            t = e.text()
            pos = self.current_pos()
            nxt = self._char_at(pos)
            prev = self._char_at(pos - 1)
            if key == Qt.Key.Key_Backspace and not self.hasSelectedText() and prev in PAIRS \
                    and PAIRS[prev] == nxt:
                self.SendScintilla(SB.SCI_SETSEL, pos - 1, pos + 1)
                self.removeSelectedText()
                return
            if t and len(t) == 1:
                if t in CLOSERS and not self.hasSelectedText() and nxt == t:
                    self.SendScintilla(SB.SCI_CHARRIGHT)
                    return
                if t in PAIRS:
                    if self.hasSelectedText():
                        sel = self.selectedText()
                        self.beginUndoAction()
                        self.replaceSelectedText(t + sel + PAIRS[t])
                        self.endUndoAction()
                        return
                    is_quote = t in "\"'`"
                    if (nxt and (nxt.isalnum() or nxt == "_")) or \
                            (is_quote and prev and (prev.isalnum() or prev == "_")):
                        return super().keyPressEvent(e)
                    self.beginUndoAction()
                    self.SendScintilla(SB.SCI_ADDTEXT, 2, (t + PAIRS[t]).encode("utf-8"))
                    self.endUndoAction()
                    self.SendScintilla(SB.SCI_GOTOPOS, pos + 1)
                    return
        super().keyPressEvent(e)

    # ------------------------------------------------------------ dikey (sütun) seçim
    def set_column_mode(self, on):
        self.column_mode = bool(on)
        self.viewport().setCursor(Qt.CursorShape.CrossCursor if on else Qt.CursorShape.IBeamCursor)
        self.statusChanged.emit()

    def rect_command(self, name):
        if not self.is_rect() or (self.selection_count() == 1 and not self.hasSelectedText()):
            # dikdörtgeni geçerli imleçten başlat (eski çapayı kullanma)
            caret = self.current_pos()
            anchor = self.SendScintilla(SB.SCI_GETANCHOR)
            self.SendScintilla(SCI_SETRECTANGULARSELECTIONANCHOR, anchor)
            self.SendScintilla(SCI_SETRECTANGULARSELECTIONANCHORVIRTUALSPACE, 0)
            self.SendScintilla(SCI_SETRECTANGULARSELECTIONCARET, caret)
            self.SendScintilla(SCI_SETRECTANGULARSELECTIONCARETVIRTUALSPACE, 0)
            self.SendScintilla(SB.SCI_CHOOSECARETX)
        self.SendScintilla(RECT_COMMANDS[name])
        self.statusChanged.emit()

    def _point_to_virtual(self, pt):
        """Fare noktası -> (konum, sanal boşluk) — satır sonunun ötesine de seçilebilir."""
        x, y = int(pt.x()), int(pt.y())
        pos = self.SendScintilla(SB.SCI_POSITIONFROMPOINT, x, y)
        line = self.SendScintilla(SB.SCI_LINEFROMPOSITION, pos)
        end = self.SendScintilla(SB.SCI_GETLINEENDPOSITION, line)
        vs = 0
        if pos >= end:
            pos = end
            end_x = self.SendScintilla(SB.SCI_POINTXFROMPOSITION, 0, end)
            space_w = max(1, self.SendScintilla(SB.SCI_TEXTWIDTH, 32, b" "))
            if x > end_x:
                vs = int(round((x - end_x) / space_w))
        return pos, vs

    def _in_text_area(self, pt):
        margins = sum(self.marginWidth(i) for i in range(5))
        return pt.x() > margins

    def _wants_rect(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return False
        mods = e.modifiers()
        alt = bool(mods & Qt.KeyboardModifier.AltModifier)
        return (self.column_mode or alt) and not (mods & Qt.KeyboardModifier.ShiftModifier and not alt) \
            and self._in_text_area(e.position())

    def mousePressEvent(self, e):
        if self._wants_rect(e):
            pos, vs = self._point_to_virtual(e.position())
            self._rect_drag = (pos, vs)
            self.setFocus()
            self.SendScintilla(SCI_SETRECTANGULARSELECTIONANCHOR, pos)
            self.SendScintilla(SCI_SETRECTANGULARSELECTIONANCHORVIRTUALSPACE, vs)
            self.SendScintilla(SCI_SETRECTANGULARSELECTIONCARET, pos)
            self.SendScintilla(SCI_SETRECTANGULARSELECTIONCARETVIRTUALSPACE, vs)
            self.statusChanged.emit()
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._rect_drag is not None and e.buttons() & Qt.MouseButton.LeftButton:
            pt = e.position()
            vp = self.viewport().rect()
            # kenara gelince otomatik kaydır
            if pt.y() < 0:
                self.SendScintilla(SB.SCI_LINESCROLL, 0, -1)
            elif pt.y() > vp.height():
                self.SendScintilla(SB.SCI_LINESCROLL, 0, 1)
            pos, vs = self._point_to_virtual(pt)
            self.SendScintilla(SCI_SETRECTANGULARSELECTIONCARET, pos)
            self.SendScintilla(SCI_SETRECTANGULARSELECTIONCARETVIRTUALSPACE, vs)
            self.statusChanged.emit()
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._rect_drag is not None:
            self._rect_drag = None
            self.selectionChanged.emit()
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.focused.emit()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            return
        super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            return
        super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            e.acceptProposedAction()
            self.filesDropped.emit(paths)
            return
        super().dropEvent(e)
