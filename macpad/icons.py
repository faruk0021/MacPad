"""Araç çubuğu ve sekme simgeleri (özgün SVG çizimler, çalışma anında render edilir)."""
from PyQt6.QtCore import QByteArray, Qt, QRectF
from PyQt6.QtGui import QIcon, QPixmap, QPainter
from PyQt6.QtSvg import QSvgRenderer

B, G, R, Y, P, GR, DB = "#2B79D0", "#3FA34D", "#D9534F", "#F0B429", "#8E5BD0", "#6B7280", "#1F4E8C"


def _disk(color):
    return (f'<rect x="3" y="3" width="18" height="18" rx="2.5" fill="{color}"/>'
            f'<rect x="7" y="3" width="10" height="6" fill="#fff" opacity=".9"/>'
            f'<rect x="13.5" y="4" width="2" height="4" fill="{color}"/>'
            f'<rect x="6" y="13" width="12" height="8" rx="1" fill="#fff" opacity=".85"/>')


def _page(fill="#fff", stroke=GR):
    return (f'<path d="M5 2h10l5 5v15H5z" fill="{fill}" stroke="{stroke}" stroke-width="1.3" stroke-linejoin="round"/>'
            f'<path d="M15 2v5h5" fill="none" stroke="{stroke}" stroke-width="1.3" stroke-linejoin="round"/>')


SVGS = {
    "new": _page() + f'<circle cx="17" cy="17" r="5" fill="{G}"/><path d="M17 14v6M14 17h6" stroke="#fff" stroke-width="2"/>',
    "open": f'<path d="M2 6h7l2 2h10v12H2z" fill="{Y}"/><path d="M2 20l3-9h18l-3 9z" fill="#F7CD5D" stroke="#C99712" stroke-width=".8"/>',
    "save": _disk(B),
    "save_all": f'<g transform="translate(-2,-2) scale(.85)">{_disk(DB)}</g><g transform="translate(5,5) scale(.8)">{_disk(B)}</g>',
    "close": _page() + f'<circle cx="17" cy="17" r="5" fill="{R}"/><path d="M15 15l4 4M19 15l-4 4" stroke="#fff" stroke-width="1.8"/>',
    "close_all": f'<g transform="translate(-2,-1)">{_page("#eee")}</g>' + _page() + f'<circle cx="17" cy="17" r="5" fill="{R}"/><path d="M15 15l4 4M19 15l-4 4" stroke="#fff" stroke-width="1.8"/>',
    "print": f'<rect x="6" y="2" width="12" height="7" fill="#fff" stroke="{GR}"/><rect x="2" y="8" width="20" height="9" rx="2" fill="{GR}"/><rect x="6" y="14" width="12" height="8" fill="#fff" stroke="{GR}"/><circle cx="18" cy="11" r="1" fill="{G}"/>',
    "cut": f'<circle cx="7" cy="18" r="3" fill="none" stroke="{R}" stroke-width="2"/><circle cx="17" cy="18" r="3" fill="none" stroke="{R}" stroke-width="2"/><path d="M9 16L17 3M15 16L7 3" stroke="{GR}" stroke-width="2"/>',
    "copy": f'<rect x="3" y="3" width="12" height="14" rx="1" fill="#fff" stroke="{GR}" stroke-width="1.3"/><rect x="9" y="7" width="12" height="14" rx="1" fill="#E3EEFB" stroke="{B}" stroke-width="1.3"/>',
    "paste": f'<rect x="4" y="4" width="14" height="18" rx="2" fill="#C69C6D"/><rect x="8" y="2" width="6" height="4" rx="1" fill="{GR}"/><rect x="10" y="9" width="11" height="13" rx="1" fill="#fff" stroke="{B}"/>',
    "undo": f'<path d="M9 7H15a6 6 0 010 12H8" fill="none" stroke="{B}" stroke-width="2.5" stroke-linecap="round"/><path d="M10 2L4 7l6 5z" fill="{B}"/>',
    "redo": f'<path d="M15 7H9a6 6 0 000 12h7" fill="none" stroke="{B}" stroke-width="2.5" stroke-linecap="round"/><path d="M14 2l6 5-6 5z" fill="{B}"/>',
    "find": f'<circle cx="10" cy="10" r="6" fill="#E3EEFB" stroke="{B}" stroke-width="2.5"/><path d="M14.5 14.5L21 21" stroke="{GR}" stroke-width="3" stroke-linecap="round"/>',
    "replace": f'<circle cx="8" cy="8" r="5" fill="#E3EEFB" stroke="{B}" stroke-width="2"/><path d="M11.5 11.5L15 15" stroke="{GR}" stroke-width="2.5"/><path d="M13 21h8M17 17l4 4-4 4" fill="none" stroke="{G}" stroke-width="2"/><rect x="14" y="2" width="8" height="6" rx="1" fill="{Y}"/>',
    "zoom_in": f'<circle cx="10" cy="10" r="7" fill="#fff" stroke="{B}" stroke-width="2"/><path d="M10 6v8M6 10h8" stroke="{G}" stroke-width="2.2"/><path d="M15 15l6 6" stroke="{GR}" stroke-width="3"/>',
    "zoom_out": f'<circle cx="10" cy="10" r="7" fill="#fff" stroke="{B}" stroke-width="2"/><path d="M6 10h8" stroke="{R}" stroke-width="2.2"/><path d="M15 15l6 6" stroke="{GR}" stroke-width="3"/>',
    "sync": f'<rect x="2" y="3" width="9" height="18" fill="#fff" stroke="{GR}"/><rect x="13" y="3" width="9" height="18" fill="#fff" stroke="{GR}"/><path d="M6.5 7v10M17.5 7v10" stroke="{B}" stroke-width="2"/><path d="M4.5 9l2-2.5 2 2.5M15.5 15l2 2.5 2-2.5" fill="none" stroke="{B}" stroke-width="1.5"/>',
    "wrap": f'<path d="M3 5h18M3 11h14a3 3 0 010 6h-5" fill="none" stroke="{GR}" stroke-width="2"/><path d="M13 14l-3 3 3 3z" fill="{B}"/><path d="M3 17h5" stroke="{GR}" stroke-width="2"/>',
    "all_chars": f'<path d="M10 3h9M14 3v18M18 3v18" stroke="{B}" stroke-width="2"/><path d="M10 3a5 5 0 000 10h4" fill="{B}"/>',
    "indent_guide": f'<path d="M4 3v18M10 7v14" stroke="{GR}" stroke-width="1.3" stroke-dasharray="2 2"/><path d="M8 5h12M14 9h7M14 13h7M8 17h12" stroke="{B}" stroke-width="2"/>',
    "doc_map": f'<rect x="3" y="2" width="18" height="20" rx="1.5" fill="#fff" stroke="{GR}"/><rect x="5" y="8" width="14" height="7" fill="{B}" opacity=".25" stroke="{B}"/><path d="M6 5h8M6 10h10M6 13h7M6 18h9" stroke="{GR}" stroke-width="1.2"/>',
    "func_list": f'<text x="1" y="17" font-family="Georgia" font-style="italic" font-weight="bold" font-size="15" fill="{P}">f</text><path d="M11 6h10M11 12h10M11 18h10" stroke="{B}" stroke-width="2"/>',
    "folder_ws": f'<path d="M2 5h7l2 2h11v13H2z" fill="{Y}"/><path d="M7 11v6h3M7 14h3M12 13h6M12 17h6" stroke="#8A6200" stroke-width="1.4" fill="none"/>',
    "doc_list": f'<rect x="3" y="3" width="18" height="18" rx="2" fill="#fff" stroke="{GR}"/><path d="M6 8h2M6 12h2M6 16h2" stroke="{B}" stroke-width="2"/><path d="M10 8h8M10 12h8M10 16h8" stroke="{GR}" stroke-width="1.6"/>',
    "monitor": f'<path d="M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z" fill="#fff" stroke="{GR}" stroke-width="1.5"/><circle cx="12" cy="12" r="4" fill="{B}"/><circle cx="12" cy="12" r="1.6" fill="#111"/>',
    "rec": f'<circle cx="12" cy="12" r="8" fill="{R}" stroke="#9E2B27" stroke-width="1.2"/>',
    "stop": f'<rect x="5" y="5" width="14" height="14" rx="1.5" fill="{GR}"/>',
    "play": f'<path d="M7 4l13 8-13 8z" fill="{G}"/>',
    "play_multi": f'<path d="M3 4l9 8-9 8z" fill="{G}"/><path d="M11 4l9 8-9 8z" fill="{G}" opacity=".7"/>',
    "save_macro": _disk(P) + f'<circle cx="19" cy="19" r="4" fill="{R}"/>',
    "run": '<rect x="2" y="3" width="20" height="18" rx="2" fill="#24292F"/><path d="M6 9l4 3-4 3" fill="none" stroke="#3FDC6A" stroke-width="2"/><path d="M12 16h6" stroke="#fff" stroke-width="2"/>',
    "bookmark": f'<circle cx="12" cy="12" r="7" fill="{B}" stroke="{DB}" stroke-width="1.5"/>',
    "pin": f'<path d="M14 2l8 8-3 1-4 4 1 5-2 1-4-5-6 6-1-1 6-6-5-4 1-2 5 1 4-4z" fill="{R}"/>',
    "disk_saved": _disk(B),
    "disk_modified": _disk(R),
    "disk_readonly": _disk("#9CA3AF"),
    "column": f'<rect x="3" y="3" width="18" height="18" fill="#fff" stroke="{GR}" stroke-dasharray="3 2"/><rect x="9" y="3" width="6" height="18" fill="{B}" opacity=".45"/>',
    "split": f'<rect x="2" y="3" width="20" height="18" rx="1.5" fill="#fff" stroke="{GR}"/><path d="M12 3v18" stroke="{B}" stroke-width="2"/>',
}

# ------------------------------------------------------------------ modern (çizgi) set
_FILE = 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z M14 3v5h5'
_SAVE = 'M5 5a2 2 0 0 1 2-2h9l3 3v13a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2z M8 3v5h7V3 M8 21v-6h8v6'
_FIND = '<circle cx="11" cy="11" r="6.5"/><path d="M20.5 20.5l-4.6-4.6"/>'

MODERN = {
    "new": f'<path d="{_FILE} M12 11v6 M9 14h6"/>',
    "open": '<path d="M3 7.5V6a2 2 0 0 1 2-2h4l2 2.2h6a2 2 0 0 1 2 2V10"/><path d="M3.3 19.2L5.6 11.4A2 2 0 0 1 7.5 10H20a1 1 0 0 1 1 1.3l-2 6.6a2 2 0 0 1-1.9 1.4H5a2 2 0 0 1-1.7-1"/>',
    "save": f'<path d="{_SAVE}"/>',
    "save_all": '<path d="M8 6.5a2 2 0 0 1 2-2h7.5L20 7v10.5a2 2 0 0 1-2 2h-8a2 2 0 0 1-2-2z M11 4.5v4h5.5v-4 M11 19.5v-5h6v5"/><path d="M5 8v11a2 2 0 0 0 2 2h9" opacity=".6"/>',
    "close": f'<path d="{_FILE} M10 12.5l4 4 M14 12.5l-4 4"/>',
    "close_all": '<path d="M15 5H9a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V9z M15 5v4h4 M11 13l4 4 M15 13l-4 4"/><path d="M4 7v12a2 2 0 0 0 2 2" opacity=".6"/>',
    "print": '<path d="M7 9V3.5h10V9 M7 17H5a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2h-2"/><rect x="7" y="14" width="10" height="7" rx="1"/>',
    "cut": '<circle cx="6" cy="18" r="2.8"/><circle cx="18" cy="18" r="2.8"/><path d="M8 16L19 3 M16 16L5 3"/>',
    "copy": '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4.5A1.5 1.5 0 0 1 3 13.5v-9A1.5 1.5 0 0 1 4.5 3h9A1.5 1.5 0 0 1 15 4.5V5"/>',
    "paste": '<rect x="8" y="2.5" width="8" height="4" rx="1"/><path d="M16 4.5h2a2 2 0 0 1 2 2V19a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6.5a2 2 0 0 1 2-2h2"/>',
    "undo": '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    "redo": '<path d="M15 14l5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>',
    "find": _FIND,
    "replace": '<circle cx="10" cy="10" r="5.5"/><path d="M14 14l3.5 3.5"/><path d="M15 3.5h5.5V9" stroke="{a}"/><path d="M20.5 3.5L16 8" stroke="{a}"/>',
    "zoom_in": _FIND + '<path d="M11 8v6 M8 11h6"/>',
    "zoom_out": _FIND + '<path d="M8 11h6"/>',
    "sync": '<rect x="3" y="4" width="7.5" height="16" rx="1.5"/><rect x="13.5" y="4" width="7.5" height="16" rx="1.5"/><path d="M6.75 8.5v7 M17.25 8.5v7 M5 10.5l1.75-2 1.75 2 M15.5 13.5l1.75 2 1.75-2" stroke="{a}"/>',
    "wrap": '<path d="M3 6h18 M3 12h15a3 3 0 0 1 0 6h-4 M3 18h7"/><path d="M16 16l-2 2 2 2" stroke="{a}"/>',
    "all_chars": '<path d="M13 4v16 M17 4v16 M19 4H9.5a4.5 4.5 0 0 0 0 9H13"/>',
    "indent_guide": '<path d="M7 7h14 M11 12h10 M11 17h10"/><path d="M4 4v16" stroke-dasharray="2 3" stroke="{a}"/>',
    "doc_map": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M7.5 6.5h6 M7.5 17.5h7"/><rect x="6.5" y="9.5" width="11" height="5" rx="1" stroke="{a}" fill="{a}" fill-opacity=".18"/>',
    "func_list": '<path d="M8 3H7a2 2 0 0 0-2 2v5a2 2 0 0 1-2 2 2 2 0 0 1 2 2v5a2 2 0 0 0 2 2h1 M16 3h1a2 2 0 0 1 2 2v5a2 2 0 0 0 2 2 2 2 0 0 0-2 2v5a2 2 0 0 1-2 2h-1"/>',
    "folder_ws": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "doc_list": '<path d="M9 6h12 M9 12h12 M9 18h12"/><path d="M4 6h.5 M4 12h.5 M4 18h.5" stroke-width="2.6"/>',
    "monitor": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3" stroke="{a}"/>',
    "rec": '<circle cx="12" cy="12" r="6.5" fill="#E5534B" stroke="none"/>',
    "stop": '<rect x="6.5" y="6.5" width="11" height="11" rx="2" fill="{c}" stroke="none"/>',
    "play": '<path d="M8 5.5v13l10-6.5z" fill="#2EA043" stroke="#2EA043" stroke-linejoin="round"/>',
    "play_multi": '<path d="M4 6v12l7.5-6z M12.5 6v12l7.5-6z" fill="#2EA043" stroke="#2EA043" stroke-linejoin="round"/>',
    "save_macro": f'<path d="{_SAVE}"/><circle cx="18.5" cy="18.5" r="3.5" fill="#E5534B" stroke="none"/>',
    "run": '<rect x="2.5" y="4" width="19" height="16" rx="2.5"/><path d="M7 9.5l3 2.5-3 2.5 M12.5 15h4.5" stroke="{a}"/>',
    "column": '<rect x="3" y="3" width="18" height="18" rx="2" stroke-dasharray="3 2.5" opacity=".55"/><rect x="9" y="3" width="6" height="18" rx="1" stroke="{a}" fill="{a}" fill-opacity=".22"/>',
    "bookmark": '<circle cx="12" cy="12" r="6" fill="{a}" stroke="none"/>',
    "pin": '<path d="M12 17v5 M9 10.8V4h6v6.8l2.5 2.7V15h-11v-1.5z"/>',
    "split": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M12 4v16"/>',
    "tab_saved": f'<path d="{_FILE}" opacity=".75"/>',
    "tab_modified": '<circle cx="12" cy="12" r="4.5" fill="#E8913A" stroke="none"/>',
    "tab_readonly": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7.5a4 4 0 0 1 8 0V11"/>',
    "close_x": '<path d="M7 7l10 10 M17 7L7 17"/>',
    "chevron": '<path d="M6 9l6 6 6-6"/>',
    "chevron_right": '<path d="M9 6l6 6-6 6"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
}

_cache = {}


def svg_markup(name, style="Modern", c="#57606A", a="#0969DA"):
    if style == "Modern" and name in MODERN:
        body = MODERN[name].replace("{c}", c).replace("{a}", a)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{c}" '
                f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
    body = SVGS.get(name)
    if body is None:
        return None
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">{body}</svg>'


def icon(name, size=32, style="Renkli", c="#57606A", a="#0969DA"):
    if style == "Modern" and name.startswith("disk_"):
        name = {"disk_saved": "tab_saved", "disk_modified": "tab_modified",
                "disk_readonly": "tab_readonly"}[name]
    key = (name, size, style, c, a)
    if key in _cache:
        return _cache[key]
    svg = svg_markup(name, style, c, a)
    if svg is None:
        return QIcon()
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    ic = QIcon()
    for s in (size // 2, size, size * 2):
        pm = QPixmap(s, s)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(p, QRectF(0, 0, s, s))
        p.end()
        ic.addPixmap(pm)
    _cache[key] = ic
    return ic


def write_svg(path, name, c, a="#0969DA"):
    svg = svg_markup(name, "Modern", c, a)
    with open(path, "w", encoding="utf-8") as f:
        f.write(svg)
