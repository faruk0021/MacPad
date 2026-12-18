"""Dil tanımları: lexer, uzantılar, yorum işaretleri."""
import os
from PyQt6 import Qsci as Q

PLAIN = "Normal Metin"


def _cpp_variant(lang_name, keywords):
    """C++ lexer'ını farklı bir dilin anahtar kelimeleriyle kullan (Go, Rust, Swift...)."""
    class _Lexer(Q.QsciLexerCPP):
        def language(self):
            return lang_name

        def keywords(self, kw_set):
            if kw_set == 1:
                return keywords
            if kw_set == 2:
                return ""
            return super().keywords(kw_set)

    _Lexer.__name__ = "Lexer" + "".join(c for c in lang_name if c.isalnum())
    return _Lexer


GO_KW = ("break case chan const continue default defer else fallthrough for func go goto if "
         "import interface map package range return select struct switch type var "
         "bool byte complex64 complex128 error float32 float64 int int8 int16 int32 int64 "
         "rune string uint uint8 uint16 uint32 uint64 uintptr true false nil iota any "
         "append cap close copy delete len make new panic print println recover")
RUST_KW = ("as async await break const continue crate dyn else enum extern false fn for if impl "
           "in let loop match mod move mut pub ref return self Self static struct super trait "
           "true type unsafe use where while i8 i16 i32 i64 i128 isize u8 u16 u32 u64 u128 "
           "usize f32 f64 bool char str String Vec Option Some None Result Ok Err Box")
SWIFT_KW = ("associatedtype class deinit enum extension fileprivate func import init inout "
            "internal let open operator private protocol public rethrows static struct subscript "
            "typealias var break case continue default defer do else fallthrough for guard if in "
            "repeat return switch where while as Any catch false is nil super self Self throw "
            "throws true try async await some Int Double Float String Bool Character Array "
            "Dictionary Set Optional print weak unowned lazy override final mutating")
KOTLIN_KW = ("as break class continue do else false for fun if in interface is null object "
             "package return super this throw true try typealias typeof val var when while by "
             "catch constructor finally get import init set where abstract data enum final "
             "inner internal lateinit open override private protected public sealed suspend "
             "companion Int Long Double Float String Boolean Unit Any List Map println")

# ad: (lexer sınıfı, uzantılar, satır yorumu, (blok başı, blok sonu))
LANGUAGES = {
    PLAIN: (None, ["txt", "log", "text"], None, None),
    "Python": (Q.QsciLexerPython, ["py", "pyw", "pyi"], "#", None),
    "JavaScript": (Q.QsciLexerJavaScript, ["js", "mjs", "cjs", "jsx"], "//", ("/*", "*/")),
    "TypeScript": (Q.QsciLexerJavaScript, ["ts", "tsx"], "//", ("/*", "*/")),
    "JSON": (Q.QsciLexerJSON, ["json", "jsonc", "geojson"], None, None),
    "HTML / PHP": (Q.QsciLexerHTML, ["html", "htm", "xhtml", "php", "phtml", "vue", "svelte"], None, ("<!--", "-->")),
    "XML": (Q.QsciLexerXML, ["xml", "svg", "plist", "xsd", "xsl", "xslt", "csproj", "config", "xaml", "storyboard"], None, ("<!--", "-->")),
    "CSS": (Q.QsciLexerCSS, ["css", "scss", "sass", "less"], None, ("/*", "*/")),
    "C / C++": (Q.QsciLexerCPP, ["c", "h", "cpp", "hpp", "cc", "cxx", "hh", "m", "mm", "ino"], "//", ("/*", "*/")),
    "C#": (Q.QsciLexerCSharp, ["cs"], "//", ("/*", "*/")),
    "Java": (Q.QsciLexerJava, ["java"], "//", ("/*", "*/")),
    "Go": (_cpp_variant("Go", GO_KW), ["go"], "//", ("/*", "*/")),
    "Rust": (_cpp_variant("Rust", RUST_KW), ["rs"], "//", ("/*", "*/")),
    "Swift": (_cpp_variant("Swift", SWIFT_KW), ["swift"], "//", ("/*", "*/")),
    "Kotlin": (_cpp_variant("Kotlin", KOTLIN_KW), ["kt", "kts"], "//", ("/*", "*/")),
    "SQL": (Q.QsciLexerSQL, ["sql"], "--", ("/*", "*/")),
    "Bash / Shell": (Q.QsciLexerBash, ["sh", "bash", "zsh", "command", "fish"], "#", None),
    "Batch": (Q.QsciLexerBatch, ["bat", "cmd"], "REM ", None),
    "Markdown": (Q.QsciLexerMarkdown, ["md", "markdown", "mdown"], None, ("<!--", "-->")),
    "YAML": (Q.QsciLexerYAML, ["yml", "yaml"], "#", None),
    "INI / Properties": (Q.QsciLexerProperties, ["ini", "cfg", "conf", "properties", "env", "toml", "reg", "inf"], "#", None),
    "Makefile": (Q.QsciLexerMakefile, ["mk", "mak"], "#", None),
    "CMake": (Q.QsciLexerCMake, ["cmake"], "#", None),
    "Lua": (Q.QsciLexerLua, ["lua"], "--", None),
    "Ruby": (Q.QsciLexerRuby, ["rb", "rake", "gemspec"], "#", None),
    "Perl": (Q.QsciLexerPerl, ["pl", "pm"], "#", None),
    "Pascal": (Q.QsciLexerPascal, ["pas", "pp", "dpr"], "//", ("{", "}")),
    "Diff / Patch": (Q.QsciLexerDiff, ["diff", "patch"], None, None),
    "TeX / LaTeX": (Q.QsciLexerTeX, ["tex", "sty", "cls"], "%", None),
    "Matlab": (Q.QsciLexerMatlab, ["matlab"], "%", None),
    "Tcl": (Q.QsciLexerTCL, ["tcl"], "#", None),
    "VHDL": (Q.QsciLexerVHDL, ["vhd", "vhdl"], "--", None),
    "Verilog": (Q.QsciLexerVerilog, ["v", "sv", "svh"], "//", ("/*", "*/")),
    "Assembly": (Q.QsciLexerNASM, ["asm", "s", "nasm"], ";", None),
}

SPECIAL_FILENAMES = {
    "makefile": "Makefile", "gnumakefile": "Makefile",
    "cmakelists.txt": "CMake",
    "dockerfile": "Bash / Shell",
    ".bashrc": "Bash / Shell", ".zshrc": "Bash / Shell", ".bash_profile": "Bash / Shell",
    ".zprofile": "Bash / Shell", ".profile": "Bash / Shell",
    ".gitignore": "INI / Properties", ".gitconfig": "INI / Properties",
    ".editorconfig": "INI / Properties", ".env": "INI / Properties",
    "gemfile": "Ruby", "rakefile": "Ruby", "podfile": "Ruby",
}

_EXT_MAP = {}
for _name, (_lx, _exts, _lc, _bc) in LANGUAGES.items():
    for _e in _exts:
        _EXT_MAP.setdefault(_e, _name)


def language_for_path(path: str, first_line: str = "") -> str:
    if not path:
        return PLAIN
    base = os.path.basename(path).lower()
    if base in SPECIAL_FILENAMES:
        return SPECIAL_FILENAMES[base]
    ext = base.rsplit(".", 1)[-1] if "." in base else ""
    if ext in _EXT_MAP:
        return _EXT_MAP[ext]
    if first_line.startswith("#!"):
        fl = first_line.lower()
        if "python" in fl:
            return "Python"
        if "node" in fl:
            return "JavaScript"
        if "ruby" in fl:
            return "Ruby"
        if "perl" in fl:
            return "Perl"
        if any(s in fl for s in ("sh", "bash", "zsh")):
            return "Bash / Shell"
    if first_line.lstrip().startswith("<?xml"):
        return "XML"
    return PLAIN


def make_lexer(name, parent=None):
    entry = LANGUAGES.get(name)
    if not entry or entry[0] is None:
        return None
    lexer = entry[0](parent)
    return lexer


def comment_tokens(name):
    entry = LANGUAGES.get(name, LANGUAGES[PLAIN])
    return entry[2], entry[3]
