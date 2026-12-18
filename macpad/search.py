"""Bul / Değiştir / Dosyalarda Bul mantığı ve arka plan iş parçacığı."""
import fnmatch
import os
import re

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.Qsci import QsciScintillaBase as SB

from .textio import decode_bytes

MODE_NORMAL, MODE_EXTENDED, MODE_REGEX = 0, 1, 2

SKIP_DIRS = {".git", ".svn", ".hg", "node_modules", "__pycache__", ".venv", "venv",
             ".idea", ".vscode", "build", "dist", ".DS_Store"}


def unescape_extended(s: str) -> str:
    """Notepad++ 'Genişletilmiş' kip: \\n \\r \\t \\0 \\\\ \\xHH"""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            if n == "n":
                out.append("\n"); i += 2; continue
            if n == "r":
                out.append("\r"); i += 2; continue
            if n == "t":
                out.append("\t"); i += 2; continue
            if n == "0":
                out.append("\0"); i += 2; continue
            if n == "\\":
                out.append("\\"); i += 2; continue
            if n == "x" and i + 3 < len(s) + 1:
                h = s[i + 2:i + 4]
                if re.fullmatch(r"[0-9a-fA-F]{2}", h):
                    out.append(chr(int(h, 16))); i += 4; continue
        out.append(c)
        i += 1
    return "".join(out)


class SearchParams:
    def __init__(self, pattern="", replacement="", mode=MODE_NORMAL,
                 case=False, whole=False, wrap=True):
        self.pattern = pattern
        self.replacement = replacement
        self.mode = mode
        self.case = case
        self.whole = whole
        self.wrap = wrap

    def regex(self):
        """re.Pattern döndürür; hatalıysa re.error fırlatır."""
        if self.mode == MODE_REGEX:
            pat = self.pattern
        elif self.mode == MODE_EXTENDED:
            pat = re.escape(unescape_extended(self.pattern))
        else:
            pat = re.escape(self.pattern)
        if self.whole:
            pat = r"(?<!\w)(?:" + pat + r")(?!\w)"
        flags = re.MULTILINE
        if not self.case:
            flags |= re.IGNORECASE
        return re.compile(pat, flags)

    def replacer(self):
        if self.mode == MODE_REGEX:
            # $1 / ${1} sözdizimini de destekle
            tmpl = re.sub(r"\$\{(\d+)\}|\$(\d+)", lambda m: r"\g<" + (m.group(1) or m.group(2)) + ">",
                          self.replacement)
            return lambda m: m.expand(tmpl)
        rep = unescape_extended(self.replacement) if self.mode == MODE_EXTENDED else self.replacement
        return lambda m: rep


def _char_to_byte(text, c):
    return len(text[:c].encode("utf-8"))


def find_in_editor(ed, params, forward=True):
    """Bir sonraki/önceki eşleşmeyi seçer. (bulundu_mu, başa_döndü_mü)"""
    rx = params.regex()
    text = ed.text()
    raw = text.encode("utf-8")
    if forward:
        start_b = ed.SendScintilla(SB.SCI_GETSELECTIONEND)
    else:
        start_b = ed.SendScintilla(SB.SCI_GETSELECTIONSTART)
    start_c = len(raw[:start_b].decode("utf-8", errors="ignore"))
    wrapped = False
    m = None
    if forward:
        m = rx.search(text, start_c)
        if m and m.start() == m.end() == start_c:
            m = rx.search(text, start_c + 1) if start_c < len(text) else None
        if not m and params.wrap:
            m = rx.search(text, 0)
            wrapped = m is not None
    else:
        for cand in rx.finditer(text, 0, start_c):
            if cand.end() > cand.start():
                m = cand
        if not m and params.wrap:
            for cand in rx.finditer(text):
                if cand.end() > cand.start():
                    m = cand
            wrapped = m is not None
    if not m:
        return False, False
    sb = _char_to_byte(text, m.start())
    eb = sb + len(m.group(0).encode("utf-8"))
    line = ed.SendScintilla(SB.SCI_LINEFROMPOSITION, sb)
    ed.SendScintilla(SB.SCI_ENSUREVISIBLEENFORCEPOLICY, line)
    ed.SendScintilla(SB.SCI_SETSEL, sb, eb)
    return True, wrapped


def replace_current(ed, params):
    """Seçili metin eşleşiyorsa değiştirir, sonra bir sonrakini bulur."""
    rx = params.regex()
    sel = ed.selectedText()
    replaced = False
    if sel:
        m = rx.fullmatch(sel)
        if m:
            ed.replaceSelectedText(params.replacer()(m))
            replaced = True
    found, _ = find_in_editor(ed, params, True)
    return replaced, found


def replace_all(ed, params):
    rx = params.regex()
    text = ed.text()
    new, n = rx.subn(params.replacer(), text)
    if n and new != text:
        line, idx = ed.getCursorPosition()
        first = ed.firstVisibleLine()
        ed.beginUndoAction()
        ed.selectAll()
        ed.replaceSelectedText(new)
        ed.endUndoAction()
        line = min(line, ed.lines() - 1)
        ed.setCursorPosition(line, min(idx, len(ed.text(line))))
        ed.setFirstVisibleLine(first)
    return n


def count(ed, params):
    rx = params.regex()
    return sum(1 for m in rx.finditer(ed.text()) if m.end() > m.start())


def find_all_lines(text, rx, limit=20000):
    """[(satır_no(1 tabanlı), sütun, uzunluk, satır_metni)]"""
    results = []
    for ln, line in enumerate(text.splitlines(), 1):
        for m in rx.finditer(line):
            if m.end() > m.start():
                results.append((ln, m.start(), m.end() - m.start(), line))
                break
        if len(results) >= limit:
            break
    return results


class FindInFilesWorker(QThread):
    fileResults = pyqtSignal(str, list)   # yol, [(satır, sütun, uzunluk, metin)]
    progress = pyqtSignal(int)            # taranan dosya sayısı
    done = pyqtSignal(int, int, bool)     # eşleşme, dosya, durduruldu_mu

    def __init__(self, root, filters, params, recursive=True, hidden=False, parent=None):
        super().__init__(parent)
        self.root = root
        self.filters = [f.strip() for f in filters if f.strip()] or ["*"]
        self.params = params
        self.recursive = recursive
        self.hidden = hidden
        self._stop = False

    def stop(self):
        self._stop = True

    def _match_filter(self, name):
        inc = [f for f in self.filters if not f.startswith("!")]
        exc = [f[1:] for f in self.filters if f.startswith("!")]
        if inc and not any(fnmatch.fnmatch(name.lower(), f.lower()) or f in ("*.*", "*") for f in inc):
            return False
        if any(fnmatch.fnmatch(name.lower(), f.lower()) for f in exc):
            return False
        return True

    def run(self):
        rx = self.params.regex()
        total, files_hit, scanned = 0, 0, 0
        for dirpath, dirnames, filenames in os.walk(self.root):
            if self._stop:
                break
            dirnames[:] = [d for d in dirnames
                           if d not in SKIP_DIRS and (self.hidden or not d.startswith("."))]
            if not self.recursive:
                dirnames[:] = []
            for fn in filenames:
                if self._stop:
                    break
                if not self.hidden and fn.startswith("."):
                    continue
                if not self._match_filter(fn):
                    continue
                path = os.path.join(dirpath, fn)
                try:
                    if os.path.getsize(path) > 20 * 1024 * 1024:
                        continue
                    with open(path, "rb") as f:
                        data = f.read()
                except OSError:
                    continue
                scanned += 1
                if scanned % 50 == 0:
                    self.progress.emit(scanned)
                if b"\x00" in data[:4000]:
                    continue  # ikili dosya
                text, _ = decode_bytes(data)
                res = find_all_lines(text, rx, limit=2000)
                if res:
                    files_hit += 1
                    total += len(res)
                    self.fileResults.emit(path, res)
                if total > 50000:
                    self._stop = True
        self.done.emit(total, files_hit, self._stop)
