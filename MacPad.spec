# PyInstaller yapılandırması — build_app.sh tarafından kullanılır.
# -*- mode: python ; coding: utf-8 -*-

EXTS = ["txt", "log", "md", "py", "js", "ts", "json", "html", "htm", "php", "css", "xml",
        "c", "h", "cpp", "hpp", "cs", "java", "go", "rs", "swift", "kt", "sql", "sh", "bat",
        "cmd", "ps1", "yml", "yaml", "ini", "cfg", "conf", "toml", "env", "csv", "lua", "rb", "pl"]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=[("assets/icon.png", "assets")],
    hiddenimports=["PyQt6.Qsci", "PyQt6.QtPrintSupport", "PyQt6.QtSvg"],
    excludes=["tkinter", "PyQt6.QtWebEngineCore", "PyQt6.QtWebEngineWidgets",
              "PyQt6.QtQml", "PyQt6.QtQuick", "PyQt6.QtMultimedia", "PyQt6.Qt3DCore"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="MacPad",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    argv_emulation=False,
)

coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="MacPad")

app = BUNDLE(
    coll,
    name="MacPad.app",
    icon="assets/icon.icns",
    bundle_identifier="com.cihan.macpad",
    version="2.1.1",
    info_plist={
        "CFBundleName": "MacPad",
        "CFBundleDisplayName": "MacPad",
        "CFBundleShortVersionString": "2.1.1",
        "NSHighResolutionCapable": True,
        "NSRequiresAquaSystemAppearance": False,   # macOS koyu mod desteği
        "LSApplicationCategoryType": "public.app-category.developer-tools",
        "CFBundleDocumentTypes": [
            {
                "CFBundleTypeName": "Metin / Kaynak Kod",
                "CFBundleTypeRole": "Editor",
                "LSHandlerRank": "Alternate",
                "LSItemContentTypes": ["public.text", "public.plain-text", "public.source-code",
                                       "public.script", "public.data"],
                "CFBundleTypeExtensions": EXTS,
            }
        ],
    },
)
