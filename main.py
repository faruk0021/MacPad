"""MacPad — macOS için Notepad++ tarzı metin editörü.

Çalıştırma:  python3 main.py [dosya ...]
"""
import datetime
import faulthandler
import os
import sys
import traceback


def _log_dir():
    if sys.platform == "darwin":
        d = os.path.expanduser("~/Library/Logs/MacPad")
    else:
        d = os.path.join(os.path.expanduser("~"), ".macpad-logs")
    os.makedirs(d, exist_ok=True)
    return d


LOG_PATH = os.path.join(_log_dir(), "macpad.log")
_log_file = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
# Paketlenmiş (Finder'dan açılan) uygulamada stdout/stderr olmayabilir: günlüğe yönlendir
if sys.stdout is None or not hasattr(sys.stdout, "write"):
    sys.stdout = _log_file
if sys.stderr is None or not hasattr(sys.stderr, "write"):
    sys.stderr = _log_file
faulthandler.enable(_log_file)  # yerel (C/Qt) çökmeler de kaydedilir


def _log(msg):
    _log_file.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")


_log(f"--- başlatılıyor: python {sys.version.split()[0]}, platform {sys.platform}, "
     f"frozen={getattr(sys, 'frozen', False)}, argv={sys.argv}")

from PyQt6.QtCore import QEvent, QCoreApplication  # noqa: E402
from PyQt6.QtGui import QIcon  # noqa: E402
from PyQt6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from macpad import APP_NAME, ORG_NAME, APP_VERSION  # noqa: E402


def _excepthook(etype, value, tb):
    """Yakalanmamış hatalar uygulamayı kapatmasın; günlüğe yazılıp kullanıcıya gösterilsin.
    (PyQt6 varsayılanı: slot içindeki her hata uygulamayı abort ile kapatır.)"""
    text = "".join(traceback.format_exception(etype, value, tb))
    _log("YAKALANMAMIŞ HATA:\n" + text)
    if QApplication.instance() is not None:
        try:
            box = QMessageBox(QMessageBox.Icon.Warning, APP_NAME,
                              f"Beklenmeyen bir hata oluştu, uygulama çalışmaya devam ediyor.\n\n"
                              f"{etype.__name__}: {value}\n\nAyrıntılar: {LOG_PATH}")
            box.exec()
        except Exception:  # noqa: BLE001
            pass


sys.excepthook = _excepthook


class MacPadApp(QApplication):
    """Finder'dan 'Birlikte Aç' / Dock'a bırakılan dosyaları yakalar."""

    def __init__(self, argv):
        super().__init__(argv)
        self.window = None
        self._pending = []

    def event(self, e):
        if e.type() == QEvent.Type.FileOpen:
            path = e.file()
            if path:
                if self.window is not None:
                    self.window.open_file(path)
                    self.window.raise_()
                    self.window.activateWindow()
                else:
                    self._pending.append(path)
            return True
        return super().event(e)


def main():
    QCoreApplication.setOrganizationName(ORG_NAME)
    QCoreApplication.setOrganizationDomain("cihan.local")
    QCoreApplication.setApplicationName(APP_NAME)
    QCoreApplication.setApplicationVersion(APP_VERSION)

    app = MacPadApp(sys.argv)
    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")
    if os.path.exists(icon_path):
        app.setWindowIcon(QIcon(icon_path))

    from macpad.window import MainWindow
    win = MainWindow()
    app.window = win

    if win.cfg.get("remember_session"):
        win.restore_session()

    files = [a for a in sys.argv[1:] if not a.startswith("-psn_")] + app._pending
    win.open_files(files)
    if not win.all_editors():
        win.new_tab()

    win.show()
    win.update_status()
    _log("pencere açıldı")
    if os.environ.get("MACPAD_SELFTEST"):
        # CI / kurulum doğrulaması: birkaç saniye sonra başarıyla kapan
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(int(os.environ.get("MACPAD_SELFTEST_MS", "5000")),
                          lambda: (_log(f"SELFTEST OK: {len(win.all_editors())} sekme, stil={app.style().name()}"),
                                   app.quit()))
    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException:
        _log("BAŞLATMA HATASI:\n" + traceback.format_exc())
        raise
