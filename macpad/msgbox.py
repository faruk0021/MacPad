"""Güvenli mesaj kutuları: metin her zaman düz metin olarak gösterilir.

Qt'nin statik QMessageBox fonksiyonları metni otomatik olarak HTML sayabilir; dosya adı veya
dosya içeriğindeki <etiketler> böylece biçimlendirilmiş/aldatıcı mesaj üretebilir.
"""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QMessageBox

SB = QMessageBox.StandardButton


def _box(icon, parent, title, text, buttons, default=SB.NoButton):
    b = QMessageBox(icon, str(title), str(text), buttons, parent)
    b.setTextFormat(Qt.TextFormat.PlainText)
    if default != SB.NoButton:
        b.setDefaultButton(default)
    return SB(b.exec())


def question(parent, title, text, buttons=SB.Yes | SB.No, default=SB.NoButton):
    return _box(QMessageBox.Icon.Question, parent, title, text, buttons, default)


def warning(parent, title, text, buttons=SB.Ok, default=SB.NoButton):
    return _box(QMessageBox.Icon.Warning, parent, title, text, buttons, default)


def information(parent, title, text, buttons=SB.Ok, default=SB.NoButton):
    return _box(QMessageBox.Icon.Information, parent, title, text, buttons, default)


def critical(parent, title, text, buttons=SB.Ok, default=SB.NoButton):
    return _box(QMessageBox.Icon.Critical, parent, title, text, buttons, default)
