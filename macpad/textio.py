"""Dosya okuma/yazma: kodlama ve satır sonu algılama."""
import codecs
import os
import stat
import tempfile

# Görünen ad -> (python codec, BOM)
ENCODINGS = {
    "UTF-8": ("utf-8", b""),
    "UTF-8 BOM": ("utf-8", codecs.BOM_UTF8),
    "UTF-16 LE BOM": ("utf-16-le", codecs.BOM_UTF16_LE),
    "UTF-16 BE BOM": ("utf-16-be", codecs.BOM_UTF16_BE),
    "Windows-1254 (Türkçe)": ("cp1254", b""),
    "ISO-8859-9 (Türkçe)": ("iso-8859-9", b""),
    "Windows-1252": ("cp1252", b""),
    "ISO-8859-1": ("latin-1", b""),
}
DEFAULT_ENCODING = "UTF-8"

EOL_LF, EOL_CRLF, EOL_CR = "LF", "CRLF", "CR"
EOL_LABELS = {EOL_CRLF: "Windows (CR LF)", EOL_LF: "Unix (LF)", EOL_CR: "Eski Mac (CR)"}

MAX_FILE_SIZE = 200 * 1024 * 1024  # 200 MB


def decode_bytes(data: bytes, forced_encoding: str = None):
    """(metin, kodlama_adı) döndürür."""
    if forced_encoding:
        codec, bom = ENCODINGS[forced_encoding]
        if bom and data.startswith(bom):
            data = data[len(bom):]
        return data.decode(codec, errors="replace"), forced_encoding

    if data.startswith(codecs.BOM_UTF8):
        return data[3:].decode("utf-8", errors="replace"), "UTF-8 BOM"
    if data.startswith(codecs.BOM_UTF16_LE):
        return data[2:].decode("utf-16-le", errors="replace"), "UTF-16 LE BOM"
    if data.startswith(codecs.BOM_UTF16_BE):
        return data[2:].decode("utf-16-be", errors="replace"), "UTF-16 BE BOM"
    try:
        return data.decode("utf-8"), "UTF-8"
    except UnicodeDecodeError:
        pass
    try:
        return data.decode("cp1254"), "Windows-1254 (Türkçe)"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "ISO-8859-1"


def encode_text(text: str, encoding: str) -> bytes:
    codec, bom = ENCODINGS.get(encoding, ENCODINGS[DEFAULT_ENCODING])
    return bom + text.encode(codec, errors="replace")


def can_encode(text: str, encoding: str) -> bool:
    codec, _ = ENCODINGS.get(encoding, ENCODINGS[DEFAULT_ENCODING])
    try:
        text.encode(codec)
        return True
    except UnicodeEncodeError:
        return False


def detect_eol(text: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    if crlf == lf == cr == 0:
        return EOL_LF
    best = max((crlf, EOL_CRLF), (lf, EOL_LF), (cr, EOL_CR))
    return best[1]


def read_file(path: str, forced_encoding: str = None):
    """(metin, kodlama, eol) döndürür."""
    size = os.path.getsize(path)
    if size > MAX_FILE_SIZE:
        raise IOError(f"Dosya çok büyük ({size // (1024 * 1024)} MB). Sınır 200 MB.")
    with open(path, "rb") as f:
        data = f.read()
    if b"\x00" in data[:8000] and not data.startswith(
        (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
    ) and not forced_encoding:
        # İkili dosya olabilir; yine de latin-1 ile açılır (veri kaybolmaz).
        return data.decode("latin-1"), "ISO-8859-1", detect_eol(data[:65536].decode("latin-1"))
    text, enc = decode_bytes(data, forced_encoding)
    return text, enc, detect_eol(text)


def _current_umask():
    mask = os.umask(0)
    os.umask(mask)
    return mask


def write_file(path: str, text: str, encoding: str):
    """Güvenli kayıt.

    - Sembolik bağlantı hedefine yazılır (bağlantı bozulmaz, başka dizine sızmaz).
    - Geçici dosya mkstemp ile O_EXCL + 0600 açılır: önceden konmuş symlink'e yazma
      (symlink saldırısı) ve kısa süreli herkesçe-okunur kopya oluşmaz.
    - İzinler (ör. 0600 SSH anahtarı) korunur; klasöre yazılamıyorsa yerinde yazılır.
    """
    data = encode_text(text, encoding)
    target = os.path.realpath(path)
    try:
        st = os.stat(target)
        mode = stat.S_IMODE(st.st_mode)
        nlink = st.st_nlink
    except FileNotFoundError:
        mode = 0o666 & ~_current_umask()
        nlink = 1
    folder = os.path.dirname(target) or "."

    if nlink > 1 or not os.access(folder, os.W_OK):
        # sabit bağlantı (hard link) korunmalı ya da klasör yazılamaz: yerinde yaz
        with open(target, "r+b" if os.path.exists(target) else "wb") as f:
            f.write(data)
            f.truncate()
            f.flush()
            os.fsync(f.fileno())
        return

    fd, tmp = tempfile.mkstemp(dir=folder, prefix="." + os.path.basename(target) + ".", suffix=".macpad-tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
        os.replace(tmp, target)  # atomik kayıt
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
