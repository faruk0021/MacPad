"""Renk temaları ve lexer stillerini anlamsal kategorilere eşleme."""

LEXER_DEFAULT = "Lexer Varsayılanı"


def _t(dark, bg, fg, kw, st, cm, num, op, fn, pre, attr, *, caret_line, sel, margin_bg, margin_fg,
       kw2=None, bold_kw=True, italic_cm=False, err="#FF4040", accent=None):
    return {
        "dark": dark, "paper": bg, "text": fg, "caret_line": caret_line, "selection": sel,
        "margin_bg": margin_bg, "margin_fg": margin_fg,
        "caret": "#FFFFFF" if dark else "#000000",
        "brace_bg": "#3B514D" if dark else "#C8E6C9", "brace_fg": "#FFD54F" if dark else "#D32F2F",
        "guide": "#4A4E54" if dark else "#C8C8C8", "ws": "#5A5E66" if dark else "#B0B0B0",
        "smart": "#4CAF50" if dark else "#00C853", "mark": "#FFA726" if dark else "#FF9800",
        "edge": "#45494F" if dark else "#E0E0E0", "bookmark": "#4A90E2",
        "bold_kw": bold_kw, "italic_cm": italic_cm, "accent": accent or fn or "#2F6FEB",
        "cats": {
            "comment": cm, "keyword": kw, "keyword2": kw2 or fn, "string": st, "number": num,
            "operator": op, "function": fn, "preproc": pre, "attribute": attr, "error": err,
            "added": "#2EA043", "removed": "#E5534B", "default": fg,
        },
    }


THEMES = {
    "MacPad Açık": _t(False, "#FFFFFF", "#1F2328", "#8250DF", "#0A7A3E", "#8C959F", "#0550AE",
                      "#57606A", "#0969DA", "#BC4C00", "#953800",
                      caret_line="#F5F7FA", sel="#CCE4FF", margin_bg="#FFFFFF", margin_fg="#A5ADB8",
                      kw2="#CF222E", bold_kw=False, italic_cm=True, accent="#0969DA"),
    "MacPad Koyu": _t(True, "#1B1D23", "#D6DBE4", "#B48EFF", "#9DD99A", "#6B7385", "#F5A97F",
                      "#89DCEB", "#7AA2F7", "#F7C873", "#F28FAD",
                      caret_line="#23262E", sel="#2E3A52", margin_bg="#1B1D23", margin_fg="#4B5263",
                      kw2="#F28FAD", bold_kw=False, italic_cm=True, accent="#7AA2F7"),
    "Notepad++ Klasik": _t(False, "#FFFFFF", "#000000", "#0000FF", "#808080", "#008000", "#FF8000",
                           "#000080", "#8000FF", "#804000", "#FF0000",
                           caret_line="#E8E8FF", sel="#C0C0FF", margin_bg="#E4E4E4", margin_fg="#808080",
                           kw2="#8000FF", accent="#2F6FEB"),
    LEXER_DEFAULT: _t(False, "#FFFFFF", "#1E1E1E", "", "", "", "", "", "", "", "",
                      caret_line="#E8F2FE", sel="#ADD6FF", margin_bg="#F0F0F0", margin_fg="#8A8A8A",
                      accent="#2F6FEB"),
    "GitHub Açık": _t(False, "#FFFFFF", "#24292F", "#CF222E", "#0A3069", "#6E7781", "#0550AE",
                      "#24292F", "#8250DF", "#953800", "#116329",
                      caret_line="#F6F8FA", sel="#B6E3FF", margin_bg="#FFFFFF", margin_fg="#8C959F",
                      bold_kw=False, italic_cm=True),
    "Solarized Açık": _t(False, "#FDF6E3", "#586E75", "#859900", "#2AA198", "#93A1A1", "#D33682",
                         "#586E75", "#268BD2", "#CB4B16", "#B58900",
                         caret_line="#EEE8D5", sel="#E2DCC8", margin_bg="#EEE8D5", margin_fg="#93A1A1",
                         bold_kw=False, italic_cm=True),
    "Obsidian": _t(True, "#293134", "#E0E2E4", "#93C763", "#EC7600", "#66747B", "#FFCD22",
                   "#E8E2B7", "#678CB1", "#A082BD", "#8CBBAD",
                   caret_line="#2F393C", sel="#404E51", margin_bg="#3F4B4E", margin_fg="#81969A"),
    "Monokai": _t(True, "#272822", "#F8F8F2", "#F92672", "#E6DB74", "#75715E", "#AE81FF",
                  "#F92672", "#A6E22E", "#66D9EF", "#FD971F",
                  caret_line="#3E3D32", sel="#49483E", margin_bg="#2F3029", margin_fg="#8F908A",
                  bold_kw=False, italic_cm=True),
    "Dracula": _t(True, "#282A36", "#F8F8F2", "#FF79C6", "#F1FA8C", "#6272A4", "#BD93F9",
                  "#FF79C6", "#50FA7B", "#8BE9FD", "#FFB86C",
                  caret_line="#44475A", sel="#44475A", margin_bg="#21222C", margin_fg="#6272A4",
                  bold_kw=False, italic_cm=True),
    "One Dark": _t(True, "#282C34", "#ABB2BF", "#C678DD", "#98C379", "#5C6370", "#D19A66",
                   "#56B6C2", "#61AFEF", "#E5C07B", "#E06C75",
                   caret_line="#2C313C", sel="#3E4451", margin_bg="#21252B", margin_fg="#636D83",
                   bold_kw=False, italic_cm=True),
    "Solarized Koyu": _t(True, "#002B36", "#93A1A1", "#859900", "#2AA198", "#586E75", "#D33682",
                         "#93A1A1", "#268BD2", "#CB4B16", "#B58900",
                         caret_line="#073642", sel="#0E4A5A", margin_bg="#073642", margin_fg="#586E75",
                         bold_kw=False, italic_cm=True),
    "Zenburn": _t(True, "#3F3F3F", "#DCDCCC", "#F0DFAF", "#CC9393", "#7F9F7F", "#8CD0D3",
                  "#F0EFD0", "#EFEF8F", "#FFCFAF", "#DFC47D",
                  caret_line="#4F4F4F", sel="#5F5F5F", margin_bg="#353535", margin_fg="#9FAF9F"),
    "Derin Siyah": _t(True, "#000000", "#E0E0E0", "#4FC1FF", "#CE9178", "#6A9955", "#B5CEA8",
                      "#D4D4D4", "#DCDCAA", "#C586C0", "#9CDCFE",
                      caret_line="#141414", sel="#264F78", margin_bg="#0A0A0A", margin_fg="#5A5A5A",
                      bold_kw=False),
}

DEFAULT_THEME = "MacPad Açık"
DEFAULT_DARK_THEME = "MacPad Koyu"


def classify(description: str) -> str:
    """Lexer stil açıklamasını anlamsal kategoriye çevirir."""
    d = description.lower()
    if d in ("default", "identifier", "whitespace", "text", "other text in a tag") \
            or d.startswith(("default", "plain")) or d.endswith(" default"):
        return "default"
    if "highlighted identifier" in d:
        return "keyword2"
    if "comment" in d:
        return "comment"
    if any(k in d for k in ("error", "unclosed", "bad ", "invalid", "unterminated")):
        return "error"
    if any(k in d for k in ("added", "inserted")):
        return "added"
    if any(k in d for k in ("removed", "deleted")):
        return "removed"
    if any(k in d for k in ("string", "character", "quoted", "heredoc", "here document",
                            "regular expression", "regex", "backtick", "verbatim", "literal",
                            "cdata", "text block", "triple")):
        return "string"
    if "number" in d or "numeric" in d:
        return "number"
    if "code block" in d:
        return "string"
    if any(k in d for k in ("preprocessor", "pre-processor", "decorator", "directive", "pragma", "label",
                            "annotation", "processing instruction", "xml start", "xml end",
                            "php start", "script start", "sgml", "include")):
        return "preproc"
    if any(k in d for k in ("secondary", "keyword set 2", "global class", "builtin", "built-in",
                            "keyword 2", "type", "constant")):
        return "keyword2"
    if any(k in d for k in ("keyword", "reserved", "word", "command", "instruction", "header",
                            "section", "rule")):
        return "keyword"
    if any(k in d for k in ("class", "function", "method", "tag", "selector", "module",
                            "target", "entity")):
        return "function"
    if any(k in d for k in ("attribute", "property", "key", "variable", "parameter", "pseudo",
                            " id", "value", "argument", "emphasis", "strong", "link")):
        return "attribute"
    if any(k in d for k in ("operator", "punctuation", "delimiter", "brace", "bracket", "assignment")):
        return "operator"
    return "default"


def theme(name):
    return THEMES.get(name) or THEMES[DEFAULT_THEME]
